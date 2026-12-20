"""Independent owner-local scoring of retained Phase 2B candidate artefacts.

No dispatch, inference or direct execution of candidate source. The sealed
external evaluator alone evaluates reconstructed source in its isolated worker.
Pending reviews are never interpreted as zero or full pass.
"""
import json
from pathlib import Path
import tempfile

from scripts.phase2 import integration, release, scoring, source_review
from scripts.phase2.transport import CleanupUnconfirmed
from scripts.phase2b import hosted, hosted_controller, local_ledger, plan


def score_cell(config, ledger, identity, grader, counts, measurement_receipt):
    digest = integration.digest(integration.canonical(config))
    hosted.validate(config, digest, config["runner_revision"])
    release.verify_evaluator(config, grader)
    cell = identity["cell"]
    if identity != local_ledger.identity(digest, cell) or cell not in plan.plan()["cells"]:
        raise ValueError("grade cell identity mismatch")
    directory = Path(ledger) / identity["attempt_id"]
    terminal = local_ledger.read(directory / "terminal.json")
    if terminal["identity"] != identity:
        raise ValueError("terminal identity mismatch")
    if terminal["status"] != "candidate_ready_for_independent_grading":
        return {"identity": identity, "status": terminal["status"], "score": None}
    workflow = local_ledger.read(directory / "workflow.json")
    if (workflow["identity"] != identity or workflow["run"]["attempt"] != 1
            or workflow["run"]["head_sha"] != config["runner_revision"]
            or workflow["run"]["repository"] != config["repository"]):
        raise ValueError("workflow provenance mismatch")
    files = {k: (directory/k).read_bytes() for k in terminal["artefacts"]}
    files["terminal.json"] = integration.canonical(terminal)
    hosted_controller.intake(files, identity, config, workflow["run"]["id"])
    patch = files["result.patch"]
    binding = dict(task=cell["task"], attempt_id=identity["attempt_id"],
                   fixture_sha256=cell["fixture_sha256"], patch_sha256=integration.digest(patch),
                   holdout_sha256=config["holdout_sha256"], grader_revision=config["grader_revision"])
    base = dict(identity=identity, binding=binding, runner_receipt_sha256=integration.digest(files["run.json"]),
                grader_release_sha256=config["grader_release_sha256"])
    output = directory / "grade.json"
    observation_path = directory / "observation.json"
    measurement_path = directory / "measurement.json"
    if output.exists():
        raw = local_ledger.read(output)
        if any(raw.get(k) != v for k,v in base.items()):
            raise ValueError("stored grade binding mismatch")
        if raw.get("observation_sha256"):
            observation = local_ledger.read(observation_path)
            if (integration.digest(integration.canonical(observation)) != raw["observation_sha256"]
                    or raw["grade"] != scoring.score_observation(observation,binding,counts(cell["task"]))):
                raise ValueError("stored grade evidence mismatch")
        if raw.get("measurement_sha256") != integration.digest(measurement_path.read_bytes()):
            raise ValueError("stored measurement mismatch")
        return raw
    try:
        with tempfile.TemporaryDirectory(prefix="phase2b-grade-",dir=ledger) as scratch:
            source = integration.apply_patch(cell["task"],patch,Path(scratch)/"source")
            if observation_path.exists():
                observation = local_ledger.read(observation_path)
            else:
                observation = grader(binding,source)
            numeric = scoring.score_observation(observation,binding,counts(cell["task"]))
            release.verify_evaluator(config,grader)
            raw = integration.canonical(observation)
            measurement = measurement_receipt(binding)
            decoded = json.loads(measurement)
            if decoded.get("binding") != binding or "independent_reviews" not in decoded:
                raise ValueError("measurement binding or review evidence missing")
            integration.persist(measurement_path,measurement)
            integration.persist(observation_path,raw)
            result = {**base,"status":numeric["status"],"score":numeric["score"],"grade":numeric,
                      "observation_sha256":integration.digest(raw), "measurement_sha256":integration.digest(measurement)}
    except scoring.ReviewPending:
        return {**base,"status":"pending_independent_review","score":None}
    except source_review.ObservationUnverified:
        return {**base,"status":"observation_unverified","score":None}
    except (CleanupUnconfirmed,TimeoutError):
        # Retain explicit missingness; never automatically rerun the candidate.
        return {**base,"status":"evaluator_unverified","score":None}
    integration.persist(output,integration.canonical(result))
    return result
