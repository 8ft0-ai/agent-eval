#!/usr/bin/env python3
"""Reproduce aggregate-only Phase 2 analysis from the accepted owner-local CSV.
Usage: python3 comparative.py /path/to/consolidated-96.csv > comparative-tables.md
No candidate execution, inference, network, or private artefact reads.
"""
import argparse
import collections
import csv
import hashlib
import itertools
import json
import math
import pathlib
import random
import statistics

DIGEST = "fe54c61f31ab7962a07c5621248208f969b689c180944e0bf5ecaf89660f086a"
RECON = "b4b4188e1354012bfa5af4c6d81c0e963b2e5d03fb1b6e17fd0a5c3595a68f8a"
H = ("cline", "deepseek", "opencode", "pi")
M = ("lightning", "ultra", "super")
D = ("full", "partial", "zero", "ungradeable", "execution_failed", "ungradeable_assessment_limitation")
FINAL = "a0e44de2e1b8dec6f60a88cd1952cd0bfd896497"
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def val(r, k):
    return float(r[k]) if r[k] != "" else None
def success(r):
    return int(r["score"] == "100" and r["clean_exit"] == "True")
def pending(r):
    return r["analysis_disposition"] == D[-1]
def possible(r):
    return int(pending(r) and r["clean_exit"] == "True")
def med(xs):
    return statistics.median(xs) if xs else None
def fmt(x, n=1):
    return "—" if x is None else f"{x:,.{n}f}"
def pct(x):
    return fmt(100*x) + "%" if x is not None else "—"
def table(head, rows):
    print("| " + " | ".join(head) + " |")
    print("| " + " | ".join("---" for _ in head) + " |")
    for row in rows:
        print("| " + " | ".join(map(str,row)) + " |")
    print()
def partition(rows, keys):
    return [(k, list(v)) for k,v in itertools.groupby(sorted(rows,key=lambda r:tuple(r[x] for x in keys)),key=lambda r:tuple(r[x] for x in keys))]
def name(k):
    return " / ".join(s.removeprefix("phase2.") for s in k)
def counts(rs):
    c = collections.Counter(r["analysis_disposition"] for r in rs)
    assert sum(c.values()) == len(rs) and set(c) <= set(D)
    return [c[d] for d in D]
def score_summary(rs):
    s=[val(r,"score") for r in rs if r["score"]!=""]
    n=len(rs); f,p,z,u,e,m=counts(rs)
    assert len(s)==f+p+z
    return [n,f,p,z,u,e,m,len(s),pct(f/n),pct(sum(map(success,rs))/n),fmt(statistics.mean(s) if s else None),
            f"{fmt(sum(s)/n)}–{fmt((sum(s)+100*(n-len(s)))/n)}",
            f"{pct(sum(map(success,rs))/n)}–{pct((sum(map(success,rs))+sum(map(possible,rs)))/n)}"]
def score_table(groups):
    table(["Group","N","Full","Partial","Zero","Hist. U","Exec fail","Pending","Scored","Full/N","Combined/N","Scored mean","All-score bounds","Combined bounds*"],
          ([name(k)]+score_summary(rs) for k,rs in groups))
def resource_summary(rs):
    n=len(rs); s=sum(map(success,rs))
    def v(k): return [val(r,k) for r in rs if val(r,k) is not None]
    def metric(k):
        a=v(k)
        return f"{fmt(med(a),0)} [{len(a)}/{n}]"
    def per(k):
        a=v(k)
        if not s or len(a)!=n: return "—"
        return fmt(sum(a)/s,0)
    def observed_per(k):
        rr=[r for r in rs if val(r,k) is not None]; ss=sum(map(success,rr))
        return f"{fmt(sum(val(r,k) for r in rr)/ss,0)} [{len(rr)}/{n}; {ss} successes]" if ss else "—"
    return [n,s,sum(r["clean_exit"]=="True" for r in rs),metric("wall_s"),fmt(sum(v("wall_s")),0),metric("requests"),fmt(sum(v("requests")),0),metric("retries"),fmt(sum(v("retries")),0),metric("known_tokens"),fmt(sum(v("known_tokens")),0),metric("strict_tokens"),fmt(sum(v("strict_tokens")),0),per("wall_s"),observed_per("strict_tokens"),observed_per("known_tokens")]
def resource_table(groups):
    table(["Group","N","Success","Clean","Median s [coverage]","Total s","Median req","Total req","Median retry","Total retry","Median known","Known subtotal sum","Median strict","Strict total sum","All s/success","Strict/success on measured subset","Known/success on measured subset"],
          ([name(k)]+resource_summary(rs) for k,rs in groups))
def reason(r):
    return r["failure_class"] or "none"
def reliability(rs):
    return [len(rs),sum(r["clean_exit"]=="True" for r in rs),
            sum(any(x is None or x!=200 for x in json.loads(r["provider_statuses"])) for r in rs),
            sum("upstream_transport" in json.loads(r["failure_categories"]) for r in rs),
            sum("agent_nonzero_exit" in json.loads(r["failure_categories"]) for r in rs),
            sum("source_rejected" in json.loads(r["failure_categories"]) for r in rs),
            sum(r["termination_reason"]=="request_budget_exhausted" for r in rs),
            sum(r["termination_reason"]=="agent_timeout" for r in rs),
            sum(reason(r) in ("evaluator_observation_unverified","evaluator_protocol_limitation","independent_assessment_limitation") for r in rs),
            sum(r["model_identity_qualification"]=="model_identity_unverified" for r in rs)]
def rel_table(groups):
    table(["Group","N","Clean","Non-200/null provider","Transport","Nonzero agent","Source reject","Request budget","Timeout","Evaluator/review limitation","Identity unverified"],([name(k)]+reliability(rs) for k,rs in groups))
def quantile(xs,p):
    i=(len(xs)-1)*p
    a=math.floor(i); b=math.ceil(i)
    return xs[a]+(xs[b]-xs[a])*(i-a)
def pair_bounds(ps):
    n=len(ps)
    if not n:return "—"
    low=sum(success(a)-success(b)-possible(b) for a,b in ps)/n
    high=sum(success(a)+possible(a)-success(b) for a,b in ps)/n
    return f"{pct(low)} to {pct(high)}"
def paired(ps,tasks):
    n=len(ps)
    if not n:return ["0","—","—","—","—","—","—","—","—"]
    d=[success(a)-success(b) for a,b in ps]
    wins=d.count(1); losses=d.count(-1); discord=wins+losses
    prob=min(1,2*sum(math.comb(discord,i) for i in range(min(wins,losses)+1))/2**discord) if discord else 1
    cl=[[(a,b) for a,b in ps if a["task"]==t] for t in tasks]
    ns=[len(x) for x in cl]; ds=[sum(success(a)-success(b) for a,b in x) for x in cl]
    rng=random.Random(94); boot=[]
    for _ in range(10000):
        ids=[rng.randrange(8) for _ in range(8)]
        den=sum(ns[i] for i in ids)
        if den:boot.append(sum(ds[i] for i in ids)/den)
    boot.sort()
    interval=f"{pct(quantile(boot,.025))} to {pct(quantile(boot,.975))}" if len(boot)>=9500 else "—"
    loto=[(sum(d)-ds[i])/(n-ns[i]) if n>ns[i] else None for i in range(8)]
    observed=[(a,b) for a,b in ps if a["score"]!="" and b["score"]!=""]
    score_diff=med([val(a,"score")-val(b,"score") for a,b in observed])
    return [n,f"{wins}:{losses}",pct(sum(d)/n),fmt(prob,4),interval,len(boot),", ".join(map(pct,loto)),pair_bounds(ps),f"{len(observed)}; {fmt(score_diff)}"]
def efficiency(ps,tasks,metric):
    eligible=[(a,b) for a,b in ps if success(a) and success(b)]
    rr=[(a,b) for a,b in eligible if all(val(x,metric) is not None and val(x,metric)>0 for x in (a,b))]
    def reduction(p):return med([1-val(a,metric)/val(b,metric) for a,b in p])
    return [len(eligible),len(rr),pct(len(rr)/len(eligible) if eligible else None),pct(reduction(rr)),", ".join(pct(reduction([(a,b) for a,b in rr if a["task"]!=t])) for t in tasks)]
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("csv",type=pathlib.Path)
    args=ap.parse_args()
    assert digest(args.csv)==DIGEST,"unexpected dataset SHA-256"
    companion=args.csv.with_name("final-reconciliation.json")
    assert digest(companion)==RECON,"unexpected reconciliation SHA-256"
    rec=json.loads(companion.read_text())
    with args.csv.open(newline="") as f: rows=list(csv.DictReader(f))
    tasks=sorted({r["task"] for r in rows})
    grid={(r["harness"],r["model"],r["task"]):r for r in rows}
    assert len(rows)==len(grid)==len({r["attempt_id"] for r in rows})==len({r["run_id"] for r in rows})==96
    assert set(grid)==set(itertools.product(H,M,tasks)) and len(tasks)==8
    assert counts(rows)==[18,25,14,9,2,28]
    assert rec["csv_sha256"]==DIGEST and rec["duplicate_attempts"]==0
    assert [sum(val(r,k) is not None for r in rows) for k in ("wall_s","requests","retries","known_tokens","strict_tokens","score")]==[96,96,96,94,90,57]
    allg=[(("All",),rows)]
    hg=partition(rows,["harness"]); mg=partition(rows,["model"]); tg=partition(rows,["task"]); pg=partition(rows,["harness","model"])
    groups=allg+hg+mg+pg+tg
    print("# Phase 2 comparative tables\n")
    print("Accepted dataset SHA-256: `"+DIGEST+"`. Reconciliation SHA-256: `"+RECON+"`.")
    print("96 unique planned cells, 96 attempted and terminal; 57 numeric grades, 68 resolved dispositions. Two pre-inference setup failures outside the grid are not counted. No reruns. Data are owner-local; only aggregate results are published.\n")
    print("## Engineering effectiveness\n")
    print("Combined = validated full score AND clean exit. Full and combined rates use all attempted cells. Scored mean is descriptive only. All-score bounds assign every missing numerical score a hypothetical 0 or 100; these are mathematical bounds, not imputed observations. *Combined bounds retain historical ungradeable/execution failures as non-successes under the frozen operational endpoint and allow unresolved clean assessments to succeed. They do not predict missing grades.\n")
    score_table(groups)
    print("### Exact-response primary and Super alias strata\n")
    exact=[r for r in rows if r["model"] in M[:2] and r["model_identity_qualification"]=="provider_response_exact"]
    score_table([(("Primary exact-response",)+k,rs) for k,rs in partition(exact,["harness"])]+[(("Super alias",)+k,rs) for k,rs in partition([r for r in rows if r["model"]=="super"],["harness"])] )
    print("Identity qualification:",dict(collections.Counter(r["model_identity_qualification"] for r in rows)),"\n")
    print("### Observed combined success / pending (all routes; 24 per harness)\n")
    print("```")
    for k,rs in hg:
        f,p,z,u,e,m=counts(rs)
        print(f"{name(k):9s} {'#'*f}{'?'*m}{'.'*(len(rs)-f-m)}  {f}/{len(rs)}; {m} pending")
    print("```\n# confirmed full+clean; ? unresolved assessments; . other dispositions.\n")
    print("## Missingness\n")
    table(["Group","N","Numerical missing","C09 protocol","Independent evidence","Other historical/execution"],([name(k),len(rs),sum(r["score"]=="" for r in rs),sum(reason(r)=="evaluator_protocol_limitation" for r in rs),sum(reason(r)=="independent_assessment_limitation" for r in rs),sum(r["score"]=="" and not pending(r) for r in rs)] for k,rs in groups))
    print("## Reliability (overlapping event counts)\n")
    rel_table(groups)
    print("### By runner revision (not randomised; final 28-cell window vs preceding attempts)\n")
    rel_table(partition(rows,["runner_revision"])+[(("Before final",),[r for r in rows if r["runner_revision"]!=FINAL]),(("Final",),[r for r in rows if r["runner_revision"]==FINAL])])
    table(["Failure classification","Count"],sorted(collections.Counter(reason(r) for r in rows).items()))
    print("## Resource consumption\n")
    print("Wall time in seconds; tokens are provider-reported, not bills. Known subtotals can be incomplete; strict totals require complete usage. Per-success ratios include all measured attempts including failures, not just successful attempts; measured-subset denominator is the successes in that same subset. This is a screening resource proxy, not marginal successful-run cost. No numerical imputation.\n")
    resource_table(groups)
    print("### All-attempt duration distributions (seconds)\n")
    table(["Group","Min","Median","Max","Nonclean median","Nonclean max"],([name(k),fmt(min(val(r,"wall_s") for r in rs)),fmt(med([val(r,"wall_s") for r in rs])),fmt(max(val(r,"wall_s") for r in rs)),fmt(med([val(r,"wall_s") for r in rs if r["clean_exit"]!="True"])),fmt(max([val(r,"wall_s") for r in rs if r["clean_exit"]!="True"],default=None))] for k,rs in allg+hg+mg))
    print("## Matched comparisons\n")
    print("A minus B combined-success percentage points; discordances A-only:B-only; exact two-sided binomial p descriptive. Bootstrap and leave-one-task-out (LOTO) follow design seed 94, eight task clusters, 10,000 replicates. LOTO columns ordered lexicographically: "+", ".join(t.removeprefix("phase2.") for t in tasks)+". Incomplete primary identity coverage and unresolved grades block definitive ranking; interval describes observed confirmed-success endpoint, not missing-grade uncertainty. Pending bound handles the latter. Jointly scored median paired score difference is a selected-subset diagnostic.\n")
    comparisons=[]
    for a,b in itertools.combinations(H,2):
        for label,models in (("Primary exact-response",M[:2]),("Super alias",("super",)),("All routes descriptive",M)):
            ps=[(grid[a,m,t],grid[b,m,t]) for m in models for t in tasks]
            if label=="Primary exact-response":ps=[(x,y) for x,y in ps if x["model_identity_qualification"]==y["model_identity_qualification"]=="provider_response_exact"]
            comparisons.append((f"{a} vs {b}",label,ps))
    # Route comparison matches harness and task; separate alias strata remain descriptive.
    for a,b in itertools.combinations(M,2):
        ps=[(grid[h,a,t],grid[h,b,t]) for h in H for t in tasks]
        label="Exact-response route descriptive" if "super" not in (a,b) else "Alias contrast descriptive"
        if "super" not in (a,b):ps=[(x,y) for x,y in ps if x["model_identity_qualification"]==y["model_identity_qualification"]=="provider_response_exact"]
        comparisons.append((f"{a} vs {b}",label,ps))
    table(["Comparison","Stratum","N","Discordant","Observed diff","p","95% cluster interval","Valid boot","LOTO pp","Pending diff bounds","Joint scored N; median diff"],([a,l]+paired(ps,tasks) for a,l,ps in comparisons))
    print("### Matched efficiency: mutually combined-successful cells\n")
    print("Positive reduction favours A; reverse direction is explicitly reported. 15% median reduction and >=80% complete coverage are provisional meaningful criteria, subject to effectiveness, task omission and metric consistency. Empty comparisons cannot support a decision.\n")
    er=[]
    for a,l,ps in comparisons:
        for direction,pp in ((a,ps),(" vs ".join(reversed(a.split(" vs "))),[(y,x) for x,y in ps])):
            for metric in ("wall_s","strict_tokens"):
                er.append([direction,l,metric]+efficiency(pp,tasks,metric))
    table(["A vs B","Stratum","Metric","Eligible","Complete positive","Coverage","Median reduction","LOTO reductions"],er)
if __name__=="__main__":
    main()

