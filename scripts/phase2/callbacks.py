"""Trusted-side correlated observation protocol.

The host records actual callback RPCs and calculates callback replies. The
candidate's return values are observations, never scoring decisions. This is
not cryptographic attestation of Python internals or an adversarial-proof
in-process instrumentation boundary; isolation and independent source review
remain necessary. No private assertions are included here.
"""
import secrets


class Exchange:
    def __init__(self, task, op):
        self.task=task;self.op=op;self.request_id=secrets.token_hex(16);self.sequence=0;self.done=False

    def request(self,args):
        return {'request_id':self.request_id,'op':self.op,'args':args}

    def accept(self,msg,traces):
        if self.done or type(msg) is not dict or msg.get('request_id')!=self.request_id:
            raise RuntimeError('invalid observation correlation')
        if set(msg)=={'request_id','observation'}:
            obs=msg['observation']
            if type(obs) is not dict or set(obs) not in ({'value'},{'error'}):
                raise RuntimeError('invalid observation shape')
            if 'error' in obs and (type(obs['error']) is not str or len(obs['error'])>128):
                raise RuntimeError('invalid observation error')
            self.done=True
            return 'observation',obs
        if set(msg)!={'request_id','callback_seq','callback','args'}:
            raise RuntimeError('invalid callback envelope')
        seq=msg['callback_seq'];kind=msg['callback'];args=msg['args']
        if type(seq) is not int or seq!=self.sequence+1 or seq>4096:
            raise RuntimeError('invalid callback sequence')
        if type(args) is not list or len(args)!=2:
            raise RuntimeError('invalid callback arguments')
        if (kind=='lifecycle' and self.task=='phase2.plugin_lifecycle'
                and args[0] in ('start','stop') and type(args[1]) is str and 0<len(args[1])<=4096):
            value=None
        elif (kind=='transform' and self.task=='phase2.incremental_pipeline_regression'
                and type(args[0]) is str and 0<len(args[0])<=4096 and type(args[1]) is int
                and abs(args[1]).bit_length()<=4096):
            value=args[1]*3+len(args[0])
        else:raise RuntimeError('unexpected callback')
        self.sequence=seq
        # Only the trusted receiver appends observations to this trace.
        traces[kind].append(list(args))
        return 'callback',{'request_id':self.request_id,'callback_seq':seq,'value':value}
