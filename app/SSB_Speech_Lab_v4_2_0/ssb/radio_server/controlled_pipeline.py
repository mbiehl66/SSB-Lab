"""Single receiver/DSP ownership with transactional configuration replacement.

Only the capture worker processes audio. Preparing a replacement does not
open hardware or mutate the running engine. A failed preparation leaves it
untouched. The physical capture profile stays fixed until server restart.
"""
from copy import deepcopy
from threading import RLock
import math
from .filters import Pipeline
from .legacy import LegacyDSP, LockedFilters

LADDER = [(0.02,.18,.28),(.04,.2,.34),(.06,.22,.39),(.1,.25,.5),
          (.1,.3,.54),(.1,.34,.58),(.1,.42,.67),(.13,.51,.77),(.16,.6,.87),(.28,.6,.95)]
BOOL = set('enable_blanker enable_notch enable_nr enable_bandpass notch_manual adaptive_wide_noise enable_gate level_match lufs_target audible_target_enabled adjacent_enable furnace_filter_low'.split())
NUM = dict(band_low=(40,3000),band_high=(80,3900),notch_frequency=(50,3900),
           blank_threshold=(0,50),blank_max_ms=(.1,20),notch=(0,1),notch_width=(2,800),
           notch_threshold=(0,60),nr=(0,1),gate_threshold=(-100,0),gate_depth=(0,80),
           gate_hold=(0,2000),gate_release=(1,3000),gain=(.2,4),audible_target_db=(-36,-18),adjacent_frequency=(150,4200),adjacent_width=(2,800),solar_margin=(0,16))
ENUM = dict(blanker_mode=('classic','v3'),band_order=(4,8),conventional_rms_mode=('classic','speech'),
            vad_mode=('off','cnn_gru','webrtc','dual','qso'),nr_method=('spectral',))
STAGES = {'mask','spectral','multi'}
DEFAULTS = dict(enable_blanker=True,enable_notch=True,enable_nr=True,enable_bandpass=True,
                band_low=80,band_high=3000,band_order=4,notch_manual=False,notch_frequency=1200,
                blank_threshold=11,blank_max_ms=2,blanker_mode='classic',notch=.7,notch_width=8,
                notch_threshold=14,nr=.5,nr_method='spectral',
                chain_order=['mask','spectral','multi'],chain_enabled=dict(mask=True,spectral=True,multi=True),
                chain_strength=dict(mask=.25,spectral=.5,multi=.1),adaptive_wide_noise=False,
                enable_gate=False,gate_threshold=-34,gate_depth=16,gate_hold=80,gate_release=140,
                gain=1.,level_match=True,conventional_rms_mode='speech',lufs_target=False,
                audible_target_enabled=False,audible_target_db=-28,vad_mode='off',
                adjacent_enable=False,adjacent_frequency=3100,adjacent_width=300,
                furnace_filter_low=False,solar_margin=0)

def validate_params(patch):
    if not isinstance(patch,dict): raise ValueError('settings must be an object')
    out={}
    for k,v in patch.items():
        if k in BOOL:
            if type(v) is not bool: raise ValueError('Invalid switch '+k)
        elif k in NUM:
            lo,hi=NUM[k]
            if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:
                raise ValueError('Invalid numeric setting '+k)
        elif k in ENUM:
            if v not in ENUM[k]: raise ValueError('Invalid option '+k)
        elif k=='chain_order':
            if not isinstance(v,list) or len(v)!=3 or set(v)!=STAGES: raise ValueError('Invalid chain order')
        elif k in ('chain_enabled','chain_strength'):
            if not isinstance(v,dict) or set(v)!=STAGES: raise ValueError('Invalid chain '+k)
            if k=='chain_enabled' and any(type(x) is not bool for x in v.values()):raise ValueError(k)
            if k=='chain_strength' and any(type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=1 for x in v.values()):raise ValueError(k)
        else: continue  # legacy browser-only display fields, not server configuration
        out[k]=deepcopy(v)
    return out

class ControlledPipeline(Pipeline):
    def __init__(self, receiver, mode, engine='conventional', config=None, factory=None):
        self.receiver,self.mode=receiver,receiver.mode
        self.filters=LockedFilters()
        self.lock=RLock()
        self.base=deepcopy(config or {})
        self.factory=factory or self.make_engine
        self.settings=deepcopy(DEFAULTS)
        self.settings.update(validate_params(self.base.get('params',{})))
        self.settings['vad_mode']='qso' if self.base.get('qso') is not None else (self.base.get('vad') or {}).get('mode',self.settings['vad_mode'])
        if 'solar_margin' in self.base:self.settings['solar_margin']=self.base['solar_margin']
        if 'furnace_floor' in self.base:self.settings['furnace_filter_low']=self.base['furnace_floor']<800
        self.current=dict(mode=mode,engine='off' if engine=='front' else engine,signal_mode=self.base.get('signal_mode','ssb'),
                          solar=bool(self.base.get('solar')),furnace=bool(self.base.get('furnace')),
                          level=4,wet=float((self.base.get('dpdf_settings') or {}).get('wet',.95)),
                          artifact=(self.base.get('dpdf_settings') or {}).get('artifactMode','mild'),
                          input_guard=bool((self.base.get('dpdf_settings') or {}).get('dpdfInputGuard',False)))
        self.generation=0
        self.legacy=self.factory(*self.engine_config(self.current,self.settings))

    @staticmethod
    def make_engine(engine,contest,cfg):
        if engine=='dpdfnet' and cfg.get('scheduled_neural'):
            from .scheduled_neural import ScheduledNeural
            return ScheduledNeural(engine,contest,cfg)
        return LegacyDSP(engine,contest,cfg)

    def engine_config(self,state,params):
        cfg=deepcopy(self.base);p=deepcopy(params)
        if p['band_low']>=p['band_high']:raise ValueError('Band edges out of order')
        contest=state['mode']=='contest';digital=state['signal_mode']=='digital'
        for k in ('qso','vad','reference_buffer_ms'):cfg.pop(k,None)
        enabled=state['engine']!='off' and not digital
        engine=state['engine'] if enabled else 'conventional'
        if engine=='front':engine='conventional'
        p['enable_nr']=p['enable_nr'] and enabled;p['enable_gate']=p['enable_gate'] and enabled
        if digital:
            p.update(enable_nr=False,enable_gate=False,blanker_mode='classic')
        # The digital entry command saves SSB switches and defaults them off;
        # explicit digital-mode overrides remain possible, as in the original UI.
        p['fast_path']=(contest or digital) and not (p['enable_nr'] and (any(p['chain_enabled'].values()) or p['enable_gate']))
        p['low_latency']=contest
        p['gain']=1. # only the shared output owns user gain
        solar=state['solar'] and p['enable_notch'] and not p['notch_manual']
        furnace=state['furnace'] and p['enable_notch'] and not p['notch_manual']
        cfg.update(params=p,solar=solar,furnace=furnace,
                   auto_notch=p['enable_notch'] and not p['notch_manual'] and not(solar or furnace),
                   signal_mode=state['signal_mode'],async_tracking=True,
                   separate_front=True, solar_profile=self.base.get('solar_profile','fast60'),
                   solar_margin=p['solar_margin'],furnace_floor=(200 if digital else 120) if p['furnace_filter_low'] else 800)
        cfg.pop('notches',None)
        if p['enable_notch'] and p['notch_manual']:
            cfg['notches']=[dict(freq=p['notch_frequency'],width=p['notch_width'],depth=1.,kind='manual')]
        cfg['adjacent_notches']=[dict(freq=p['adjacent_frequency'],width=p['adjacent_width'],depth=1.,kind='adjacent')] if p['enable_notch'] and p['adjacent_enable'] else []
        cfg['output']=dict(self.base.get('output') or {},match=params['level_match'],mode=params['conventional_rms_mode'],
                           gain=params['gain'],bypass=not enabled,lufsTarget=params['lufs_target'],
                           audibleTargetEnabled=params['audible_target_enabled'],audibleTargetDb=params['audible_target_db'],
                           finalBandLimit=p['enable_bandpass'],finalBandLow=p['band_low'],finalBandHigh=p['band_high'],finalBandOrder=p['band_order'])
        if not contest and not digital and enabled:
            if params['vad_mode']=='qso':cfg['qso']=deepcopy(self.base.get('qso') or {})
            elif params['vad_mode']!='off':cfg['vad']=dict(self.base.get('vad') or {},mode=params['vad_mode'])
        if engine=='dpdfnet':
            # Retain explicit calibrated server configuration, if supplied.
            # Browser baseline: 20 ms packets and 60 ms Contest buffer. The
            # measured 10 ms scheduled profiles remain explicit opt-ins.
            cfg['dpdf_buffer_ms']=self.base.get('dpdf_buffer_ms',60 if contest else 120)
            cfg['dpdf_packet_ms']=self.base.get('dpdf_packet_ms',20)
            cfg['dpdf_settings']=dict(self.base.get('dpdf_settings') or {},wet=state['wet'],
                                     artifactMode=state['artifact'],dpdfInputGuard=state['input_guard'])
            if cfg.get('scheduled_neural') and (cfg.get('vad') or {}).get('mode') not in (None,'cnn_gru'):
                raise ValueError('Scheduled neural supports CNN-GRU or QSO evidence only')
        else:cfg.pop('scheduled_neural',None)
        return engine,contest,cfg

    def snapshot(self):
        with self.lock:return dict(deepcopy(self.current),params=deepcopy(self.settings),generation=self.generation)

    def command(self,cmd):
        with self.lock:
            state=deepcopy(self.current);p=deepcopy(self.settings)
        typ=cmd.get('type');value=cmd.get('value')
        if typ=='settings':
            p.update(validate_params(cmd.get('params')))
            for k in ('solar','furnace','input_guard'):
                if k in cmd:
                    if type(cmd[k]) is not bool:raise ValueError(k)
                    state[k]=cmd[k]
            if 'wet' in cmd:
                v=cmd['wet']
                if type(v) not in (int,float) or not 0<=v<=1:raise ValueError('Invalid neural mix')
                state['wet']=v
            if 'artifact' in cmd:
                if cmd['artifact'] not in ('off','mild','strong'):raise ValueError('Invalid artifact setting')
                state['artifact']=cmd['artifact']
        elif typ=='engine':
            if value not in ('off','conventional','dpdfnet'):raise ValueError('Unsupported engine')
            state['engine']=value
        elif typ=='listening':
            if value not in ('casual','normal','contest'):raise ValueError('Unknown listening mode')
            state['mode']='contest' if value=='contest' else 'normal'
        elif typ=='app_mode':
            if value not in ('ssb','digital'):raise ValueError('Invalid app mode')
            if value!=state['signal_mode']:
                if value=='digital':
                    state['ssb_switches']={k:p[k] for k in ('enable_blanker','enable_notch')}
                    state['ssb_combs']={k:state[k] for k in ('solar','furnace')}
                    p.update(enable_blanker=False,enable_notch=False)
                    state.update(solar=False,furnace=False)
                else:
                    p.update(state.pop('ssb_switches',{}));state.update(state.pop('ssb_combs',{}))
                state['signal_mode']=value
        elif typ=='band':
            p.update(validate_params(dict(band_low=cmd.get('low'),band_high=cmd.get('high'))))
        elif typ=='band_order':p.update(validate_params(dict(band_order=value)))
        elif typ=='preset':
            if type(value) not in (float,int) or not 0.1<=value<=3.0:raise ValueError('Invalid bandwidth')
            w=round(value*1000);p['band_low'],p['band_high']={2000:(500,2500),2400:(300,2700),2700:(150,2850),3000:(80,3000)}.get(w,(max(80,3000-w),3000))
        elif typ=='digital_band':
            if type(value) not in (int,float) or not 50<=value<=3000:raise ValueError('Invalid digital bandwidth')
            c=(p['band_low']+p['band_high'])/2;lo=max(80,min(3000-value,c-value/2));p.update(band_low=lo,band_high=lo+value)
        elif typ=='toggle':
            key=cmd.get('id')
            if key in ('solar_comb','furnace_comb'):
                k=key.split('_')[0];state[k]=not state[k]
                if state[k]:p['enable_notch']=True
            elif key in ('enable_blanker','enable_notch','enable_nr','enable_bandpass','enable_gate'):
                p[key]=not p[key]
                if key=='enable_notch' and not p[key]:state.update(solar=False,furnace=False)
            else:raise ValueError('Unsupported toggle')
        elif typ=='suppress':
            delta=cmd.get('delta')
            if type(delta) is not int or delta not in (-1,1):raise ValueError('Invalid suppression step')
            level=max(1,min(10,state['level']+delta));state['level']=level
            m,k,s=LADDER[level-1];p.update(nr=s,chain_order=['mask','spectral','multi'],chain_strength=dict(mask=k,spectral=s,multi=m),chain_enabled=dict(mask=k>0,spectral=s>0,multi=m>0),enable_nr=True,level_match=True)
        else:raise ValueError('Unsupported command '+str(typ))
        if not p['enable_notch']:state.update(solar=False,furnace=False)
        if state==self.current and p==self.settings:return self.snapshot()
        cfg=self.engine_config(state,p)
        # Gain and CF strength-only edits do not require fresh model/FFT state.
        old_cfg=self.engine_config(self.current,self.settings)
        if hasattr(self.legacy,'update_levels') and cfg[:2]==old_cfg[:2]:
            before,after=deepcopy(old_cfg[2]),deepcopy(cfg[2])
            for d in (before,after):
                for key in ('nr','chain_strength'):d['params'].pop(key,None)
                d['output'].pop('gain',None)
            if before==after:
                with self.lock:
                    self.legacy.update_levels(cfg[2]);self.current=state;self.settings=p
                return self.snapshot()
        # Preparation occurs on the HTTP control worker, not the capture thread.
        replacement=self.factory(*cfg)
        with self.lock:
            old=self.legacy
            self.legacy=replacement;self.current=state;self.settings=p;self.generation+=1
        old.close()
        return self.snapshot()

    def process_demodulated(self,samples):
        with self.lock:
            y=self.filters.process(self.legacy.process(samples));self.render_generation=self.generation
            return y

    def reset(self):
        with self.lock:
            self.receiver.reset();self.legacy.reset()
            with self.filters.lock:self.filters.reset()

    def close(self):
        with self.lock:self.legacy.close()
