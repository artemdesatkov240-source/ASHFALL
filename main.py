# -*- coding: utf-8 -*-
"""ASHFALL: THE LAST CHAMBER — side-view action platformer for Kivy/Pydroid 3."""
import math, random, json, os, sys, logging, traceback, faulthandler, socket, threading, time, struct, wave, shutil
try:
    import fcntl
except Exception:
    fcntl = None
from kivy.app import App
from kivy.clock import Clock
from kivy.animation import Animation
from kivy.graphics import Color, Rectangle, Ellipse, Line, RoundedRectangle, PushMatrix, PopMatrix, Rotate
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.widget import Widget
from kivy.uix.label import Label
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.button import Button
from kivy.uix.popup import Popup
from kivy.uix.slider import Slider
from kivy.uix.textinput import TextInput
from kivy.core.window import Window
try:
    from kivy.core.audio import SoundLoader
except Exception:
    SoundLoader = None
from kivy.logger import Logger

SAVE_FORMAT_VERSION = 3

def shared_save_directory(app):
    """User-visible save folder outside Android app-private storage."""
    candidates=[]
    try:
        from android.storage import primary_external_storage_path
        candidates.append(os.path.join(primary_external_storage_path(),'ASHFALL','saves'))
    except Exception:
        pass
    candidates += ['/storage/emulated/0/ASHFALL/saves','/sdcard/ASHFALL/saves',
                   os.path.join(getattr(app,'user_data_dir',os.getcwd()),'saves')]
    for folder in candidates:
        try:
            os.makedirs(folder,exist_ok=True)
            probe=os.path.join(folder,'.ashfall_write_test')
            with open(probe,'w',encoding='utf-8') as f:f.write('ok')
            os.remove(probe)
            return folder
        except Exception:
            continue
    return os.path.join(getattr(app,'user_data_dir',os.getcwd()),'saves')


# Crash diagnostics for Android/Pydroid. The log is written beside this script.
_CRASH_LOG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ashfall_crash.log')
_CRASH_LOG_HANDLER = None
_CRASH_LOG_STREAM = None
try:
    _CRASH_LOG_HANDLER = logging.FileHandler(_CRASH_LOG_PATH, mode='a', encoding='utf-8')
    _CRASH_LOG_HANDLER.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
    logging.getLogger().addHandler(_CRASH_LOG_HANDLER)
    logging.getLogger().setLevel(logging.INFO)
    Logger.addHandler(_CRASH_LOG_HANDLER)
    _CRASH_LOG_STREAM = open(_CRASH_LOG_PATH, 'a', encoding='utf-8', buffering=1)
    try:
        faulthandler.enable(file=_CRASH_LOG_STREAM, all_threads=True)
    except Exception:
        logging.exception('Could not enable faulthandler')
    logging.info('ASHFALL diagnostic logging started. Python=%s', sys.version)
except Exception:
    # Keep the game launchable even if Android denies writing beside the script.
    try:
        _CRASH_LOG_PATH = os.path.join(os.path.expanduser('~'), 'ashfall_crash.log')
        _CRASH_LOG_HANDLER = logging.FileHandler(_CRASH_LOG_PATH, mode='a', encoding='utf-8')
        _CRASH_LOG_HANDLER.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
        logging.getLogger().addHandler(_CRASH_LOG_HANDLER)
        logging.getLogger().setLevel(logging.INFO)
        Logger.addHandler(_CRASH_LOG_HANDLER)
        _CRASH_LOG_STREAM = open(_CRASH_LOG_PATH, 'a', encoding='utf-8', buffering=1)
        try: faulthandler.enable(file=_CRASH_LOG_STREAM, all_threads=True)
        except Exception: logging.exception('Could not enable faulthandler')
        logging.info('ASHFALL diagnostic logging started (home fallback).')
    except Exception:
        pass

_ORIGINAL_EXCEPTHOOK = sys.excepthook
def _ashfall_excepthook(exc_type, exc_value, exc_tb):
    try:
        logging.critical('UNHANDLED PYTHON EXCEPTION', exc_info=(exc_type, exc_value, exc_tb))
        if _CRASH_LOG_STREAM:
            _CRASH_LOG_STREAM.flush()
    finally:
        _ORIGINAL_EXCEPHOOK = _ORIGINAL_EXCEPTHOOK
        _ORIGINAL_EXCEPHOOK(exc_type, exc_value, exc_tb)
sys.excepthook = _ashfall_excepthook


def clamp(v, a, b): return max(a, min(b, v))
def length(x, y): return math.hypot(x, y)


class GameAudio:
    """Generates original scene music and distinct action SFX as WAV files."""
    RATE = 22050
    def __init__(self, directory):
        self.directory = os.path.join(directory, 'ashfall_audio')
        self.music_enabled = True; self.sfx_enabled = True
        self.music_tracks = {}; self.music = None; self.music_scene = None
        self.sounds = {}
        try:
            os.makedirs(self.directory, exist_ok=True)
            for scene in ('menu', 'level', 'boss'):
                path=os.path.join(self.directory, scene+'_music.wav')
                self._make_music(path, scene)
            specs={
                'ui_click':(880,.045,.13,'sine'), 'bow_shot':(620,.16,.22,'sweep'),
                'dash':(190,.22,.28,'whoosh'), 'sword':(310,.12,.24,'metal'),
                'swap':(520,.13,.18,'two'), 'jump':(420,.11,.16,'up'),
                'heal':(660,.30,.18,'heal'), 'hurt':(105,.18,.28,'noise'),
                'enemy_down':(245,.24,.22,'fall'), 'empty':(150,.12,.16,'low'),
                'lightning':(95,.42,.34,'noise'), 'ice_burst':(760,.24,.25,'sweep'),
                'quake':(62,.38,.32,'noise'), 'meteor':(130,.32,.30,'fall'), 'shadow_burst':(170,.42,.28,'whoosh'), 'crate_break':(260,.20,.25,'metal')}
            for name,(freq,dur,vol,kind) in specs.items():
                self._make_sfx(os.path.join(self.directory,name+'.wav'),freq,dur,vol,kind)
            if SoundLoader:
                for scene in ('menu','level','boss'):
                    snd=SoundLoader.load(os.path.join(self.directory,scene+'_music.wav'))
                    if snd: snd.loop=True; snd.volume=.24 if scene!='boss' else .30; self.music_tracks[scene]=snd
                for name in specs:
                    snd=SoundLoader.load(os.path.join(self.directory,name+'.wav'))
                    if snd:self.sounds[name]=snd
        except Exception:
            logging.exception('Audio initialization failed; game will run silently')
    def _write_wav(self,path,samples):
        with wave.open(path,'wb') as wf:
            wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(self.RATE)
            wf.writeframes(b''.join(struct.pack('<h',int(max(-1,min(1,v))*32767)) for v in samples))
    def _make_sfx(self,path,freq,duration,volume,kind):
        count=int(self.RATE*duration); out=[]
        for i in range(count):
            t=i/self.RATE; q=i/max(1,count-1); env=(1-q)**(1.5 if kind not in ('heal','two') else .8)
            f=freq
            if kind in ('sweep','whoosh','up','fall'): f=freq*(1+(1.8 if kind in ('sweep','up') else -0.65)*q)
            v=math.sin(2*math.pi*f*t)
            if kind=='whoosh': v=.55*v+.45*math.sin(2*math.pi*(freq*.42)*t)+random.uniform(-.12,.12)
            elif kind=='metal': v=.65*v+.35*math.sin(2*math.pi*freq*2.7*t)
            elif kind=='two': v=.5*v+.5*math.sin(2*math.pi*(freq*1.5)*t)
            elif kind=='heal': v=.55*v+.25*math.sin(2*math.pi*freq*1.5*t)+.2*math.sin(2*math.pi*freq*2*t)
            elif kind=='noise': v=.35*v+.65*random.uniform(-1,1)
            elif kind=='fall': v=.7*v+.3*math.sin(2*math.pi*(freq*.5)*t)
            out.append(v*volume*env)
        self._write_wav(path,out)
    def _make_music(self,path,scene):
        if scene=='menu':
            melody=[220.00,261.63,329.63,293.66,196.00,246.94,293.66,261.63]; tempo=1.15; base=.075
        elif scene=='boss':
            melody=[73.42,82.41,110.00,98.00,65.41,82.41,123.47,98.00]; tempo=.62; base=.11
        else:
            melody=[146.83,174.61,220.00,196.00,130.81,164.81,196.00,174.61]; tempo=.82; base=.085
        count=self.RATE*12; out=[]
        for i in range(count):
            t=i/self.RATE; beat=int(t/tempo)%len(melody); local=(t%tempo)/tempo
            f=melody[beat]; env=min(1.0,local*9,(1-local)*7)
            pad=math.sin(2*math.pi*f*t)*base + math.sin(2*math.pi*f*1.503*t)*base*.32
            bass=math.sin(2*math.pi*(f*.5)*t)*base*.65
            pulse=(math.sin(2*math.pi*(f*2)*t)*base*.16)*(1-local)**2
            if scene=='boss': pulse += math.sin(2*math.pi*(f*.25)*t)*.035
            out.append((pad+bass+pulse)*max(0,env))
        self._write_wav(path,out)
    def change_music(self,scene):
        if scene not in self.music_tracks or self.music_scene==scene:return
        if self.music:
            try:self.music.stop()
            except Exception:pass
        self.music_scene=scene; self.music=self.music_tracks[scene]
        if self.music_enabled:
            try:self.music.play()
            except Exception:logging.exception('Could not start %s music',scene)
    def play_music(self): self.change_music('menu')
    def stop_music(self):
        for track in self.music_tracks.values():
            try:
                if track.state=='play':track.stop()
            except Exception:pass
    def sfx(self,name='ui_click'):
        if not self.sfx_enabled:return
        snd=self.sounds.get(name)
        if snd:
            try:snd.stop(); snd.play()
            except Exception:logging.exception('Could not play sound effect %s',name)
    def toggle_music(self):
        self.music_enabled=not self.music_enabled
        if self.music_enabled:
            if self.music_scene and self.music_tracks.get(self.music_scene):
                self.music=self.music_tracks[self.music_scene]
                try:self.music.play()
                except Exception:logging.exception('Could not resume music')
            else:self.play_music()
        else:self.stop_music()
    def toggle_sfx(self):self.sfx_enabled=not self.sfx_enabled


class VirtualStick(Widget):
    def __init__(self, tint=(.83,.77,.62,.95), **kw):
        kw.setdefault('size_hint', (None, None)); super().__init__(**kw)
        self.tint=tint; self.vector=[0.,0.]; self.touch_uid=None
        self.bind(pos=self.draw, size=self.draw); self.draw()
    def draw(self, *_):
        self.canvas.clear()
        with self.canvas:
            Color(.015,.025,.025,.78); Ellipse(pos=self.pos,size=self.size)
            Color(*self.tint); Line(circle=(self.center_x,self.center_y,min(self.size)*.47),width=2.2)
            r=min(self.size)*.20
            Color(.9,.84,.69,.96)
            Ellipse(pos=(self.center_x+self.vector[0]*self.width*.29-r,self.center_y+self.vector[1]*self.height*.29-r),size=(2*r,2*r))
    def _set(self,t):
        dx,dy=t.x-self.center_x,t.y-self.center_y; lim=min(self.size)*.43; d=length(dx,dy)
        if d>lim: dx*=lim/d; dy*=lim/d
        self.vector=[clamp(dx/max(1,lim),-1,1),clamp(dy/max(1,lim),-1,1)]; self.draw()
    def on_touch_down(self,t):
        # Invisible joysticks must never steal touches from visible controls.
        if self.opacity <= 0.01:
            return False
        if self.collide_point(*t.pos) and self.touch_uid is None:
            self.touch_uid=t.uid; t.grab(self); self._set(t); return True
        return super().on_touch_down(t)
    def on_touch_move(self,t):
        # A grabbed touch may be delivered with grab_current temporarily unset
        # by Android multitouch providers. Track our own uid as the authority.
        if t.uid==self.touch_uid:
            self._set(t); return True
        return super().on_touch_move(t)
    def on_touch_up(self,t):
        if t.uid==self.touch_uid:
            try:t.ungrab(self)
            except Exception:pass
            self.touch_uid=None; self.vector=[0.,0.]; self.draw(); return True
        return super().on_touch_up(t)
    def on_touch_cancel(self,t):
        if t.uid==self.touch_uid:
            try:t.ungrab(self)
            except Exception:pass
            self.touch_uid=None; self.vector=[0.,0.]; self.draw(); return True
        return False
    def reset_touch(self):
        self.touch_uid=None; self.vector=[0.,0.]; self.draw()


class GameActionButton(Widget):
    def __init__(self, caption, callback, color, hold=False, icon_only=False, icon_text=None, **kw):
        menu_style=bool(kw.pop('menu_style', False)); kw.setdefault('size_hint',(None,None)); super().__init__(**kw)
        self.caption=caption; self.callback=callback; self.fill=color; self.hold=hold; self.icon_only=icon_only; self.icon_text=icon_text; self.menu_style=menu_style; self.touch_uid=None; self.locked=False
        self.lbl=Label(text='' if icon_only else caption,bold=True,color=(1,1,1,1),font_size='16sp',size_hint=(1,1))
        self.add_widget(self.lbl)
        self.icon_lbl=None
        if icon_text:
            self.icon_lbl=Label(text=icon_text,bold=True,color=(1,.91,.72,1),font_size='16sp',size_hint=(None,None))
            self.add_widget(self.icon_lbl)
        self.bind(pos=self.draw,size=self.draw); self.draw()
    def draw(self,*_):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*self.fill)
            if self.menu_style:
                RoundedRectangle(pos=self.pos,size=self.size,radius=[min(self.height*.22, 18)])
            else:
                Ellipse(pos=self.pos,size=self.size)
        self.lbl.pos=self.pos; self.lbl.size=self.size; self.lbl.font_size=max(10,min(self.size)*(.145 if self.icon_text else .18))
        if self.icon_lbl:
            d=min(self.size)*.43; ix=self.x+self.width*.12; iy=self.center_y-d*.5
            with self.canvas.before:
                Color(.09,.075,.055,.95); Ellipse(pos=(ix,iy),size=(d,d))
                Color(.82,.66,.39,1); Line(circle=(ix+d*.5,iy+d*.5,d*.48),width=max(1,d*.055))
            self.icon_lbl.pos=(ix,iy); self.icon_lbl.size=(d,d); self.icon_lbl.font_size=max(9,d*.55)
            self.lbl.pos=(self.x+self.width*.32,self.y); self.lbl.size=(self.width*.66,self.height)
        if self.icon_only:
            # Draw simple geometric icons: these work with every Android font.
            cx,cy=self.center; u=min(self.size)*.24
            with self.canvas.before:
                Color(.98,.91,.74,1)
                name=self.caption
                if name=='JUMP':
                    Line(points=[cx,cy-u,cx,cy+u],width=max(2,u*.22)); Line(points=[cx-u*.65,cy+u*.25,cx,cy+u,cx+u*.65,cy+u*.25],width=max(2,u*.22))
                elif name in ('ATTACK','SWORD'):
                    Line(points=[cx-u,cy-u*.65,cx+u,cy+u*.65],width=max(3,u*.24)); Line(points=[cx-u*.9,cy+u*.35,cx-u*.35,cy-u*.2],width=max(2,u*.2))
                elif name in ('BOW','FIRE'):
                    Line(points=[cx-u*.55,cy-u,cx+u*.55,cy,cx-u*.55,cy+u],width=max(2,u*.2)); Line(points=[cx-u*.65,cy,cx+u,cy],width=max(2,u*.18))
                elif name=='DASH':
                    Line(points=[cx-u,cy+u*.55,cx-u*.15,cy,cx-u,cy-u*.55],width=max(2,u*.2)); Line(points=[cx,cy+u*.55,cx+u*.85,cy,cx,cy-u*.55],width=max(2,u*.2))
                elif name=='HEAL':
                    # Clear medical cross, without a square background.
                    Rectangle(pos=(cx-u*.18,cy-u*.62),size=(u*.36,u*1.24)); Rectangle(pos=(cx-u*.62,cy-u*.18),size=(u*1.24,u*.36))
                elif name=='AUTO':
                    if getattr(self,'locked',False):
                        RoundedRectangle(pos=(cx-u*.48,cy-u*.38),size=(u*.96,u*.70),radius=[u*.12])
                        Line(points=[cx-u*.30,cy-u*.02,cx-u*.30,cy+u*.22,cx-u*.18,cy+u*.34,cx+u*.18,cy+u*.34,cx+u*.30,cy+u*.22,cx+u*.30,cy-u*.02],width=max(2,u*.16))
                    else:
                        Line(circle=(cx,cy,u*.66),width=max(2,u*.14))
                        Line(circle=(cx,cy,u*.30),width=max(2,u*.14))
                        Line(points=[cx-u*.9,cy,cx-u*.48,cy,cx-u*.25,cy+u*.25,cx,cy+u*.52,cx+u*.25,cy+u*.25,cx+u*.48,cy,cx+u*.9,cy],width=max(2,u*.13))
                elif name=='SWAP':
                    # Two compact opposing arrows indicate weapon switching.
                    Line(points=[cx-u*.62,cy+u*.28,cx+u*.48,cy+u*.28,cx+u*.20,cy+u*.52],width=max(2,u*.18))
                    Line(points=[cx+u*.62,cy-u*.28,cx-u*.48,cy-u*.28,cx-u*.20,cy-u*.52],width=max(2,u*.18))
                elif name=='RESTART':
                    Line(circle=(cx,cy,u*.8),angle_start=40,angle_end=315,width=max(2,u*.18)); Line(points=[cx+u*.55,cy+u*.55,cx+u*.9,cy+u*.55,cx+u*.9,cy+u*.2],width=max(2,u*.18))
    def on_touch_down(self,t):
        # Custom Widget handlers bypass the normal disabled/opacity filtering.
        # Hidden menu buttons overlap some gameplay controls on phone layouts.
        if self.disabled or self.opacity <= 0.01:
            return False
        if self.collide_point(*t.pos) and self.touch_uid is None:
            if self.caption == 'SWAP':
                logging.info('SWAP_TOUCH_DOWN pos=%s size=%s', t.pos, self.size)
                for handler in logging.getLogger().handlers: handler.flush()
            self.touch_uid=t.uid; t.grab(self)
            if self.hold:self.callback(True)
            return True
        return super().on_touch_down(t)
    def on_touch_cancel(self,t):
        if t.uid==self.touch_uid:
            try: t.ungrab(self)
            except Exception: pass
            self.reset_touch()
            return True
        return False
    def reset_touch(self):
        self.touch_uid=None
        if self.hold:
            try: self.callback(False)
            except Exception: pass

    def on_touch_up(self,t):
        if t.uid==self.touch_uid:
            try: t.ungrab(self)
            except Exception: pass
            self.touch_uid=None
            if self.caption == 'SWAP':
                logging.info('SWAP_TOUCH_UP inside=%s pos=%s', self.collide_point(*t.pos), t.pos)
                for handler in logging.getLogger().handlers: handler.flush()
            if self.hold:self.callback(False)
            elif self.collide_point(*t.pos):
                root=self.parent; audio=getattr(root,'audio',None)
                if audio:audio.sfx('ui_click')
                self.callback()
            return True
        return super().on_touch_up(t)


class EnemyPortraitButton(GameActionButton):
    """Bestiary entry displaying the same creature silhouette used in combat."""
    def __init__(self, caption, callback, color, creature_kind, **kw):
        self.creature_kind=creature_kind
        kw.pop('icon_text', None)
        super().__init__(caption,callback,color,**kw)
        self.creature_model=CreatureModelPreview(kind=creature_kind, size_hint=(None,None))
        self.add_widget(self.creature_model)
    def draw(self,*args):
        super().draw(*args)
        if hasattr(self,'creature_model'):
            self.creature_model.size=(self.height*.88,self.height*.88)
            self.creature_model.pos=(self.x+self.width*.035,self.y+self.height*.06)
            self.lbl.pos=(self.x+self.width*.31,self.y)
            self.lbl.size=(self.width*.66,self.height)
            self.lbl.halign='left'


class SandboxToolButton(GameActionButton):
    """Sandbox card with a real creature portrait or a purpose-drawn tool icon."""
    def __init__(self, caption, callback, color, **kw):
        # GameActionButton binds and invokes self.draw() inside its constructor.
        # Since draw() is overridden here, every attribute it reads must exist
        # before calling super().__init__(). Otherwise startup crashes before
        # the sandbox menu can even be built.
        self.icon_kind='health'
        self.creature_model=None
        super().__init__(caption, callback, color, menu_style=True, **kw)
        self.bind(pos=self.draw_tool,size=self.draw_tool)

    def set_creature(self, kind=None):
        if kind:
            if self.creature_model is None:
                self.creature_model=CreatureModelPreview(kind=kind,size_hint=(None,None))
                self.add_widget(self.creature_model)
            else:
                self.creature_model.set_kind(kind)
            self.icon_kind='creature'
            # The model is added after the button's initial layout pass.
            # Draw it immediately so the old default pictogram is cleared
            # and the creature portrait receives its real bounds.
            self.draw_tool()
        else:
            if self.creature_model is not None:
                self.remove_widget(self.creature_model); self.creature_model=None
            self.draw_tool()

    def draw(self,*args):
        super().draw(*args)
        self.draw_tool()

    def draw_tool(self,*args):
        if self.creature_model is not None:
            # Remove the default health pictogram before showing a creature.
            # Otherwise the old icon remains painted over/behind the portrait.
            self.canvas.after.clear()
            d=self.height*.88
            self.creature_model.size=(d,d)
            self.creature_model.pos=(self.x+self.width*.035,self.y+self.height*.06)
            self.lbl.pos=(self.x+self.width*.31,self.y)
            self.lbl.size=(self.width*.66,self.height)
            self.lbl.halign='left'
            return
        self.lbl.pos=(self.x+self.width*.30,self.y)
        self.lbl.size=(self.width*.67,self.height)
        self.lbl.halign='left'
        self.lbl.font_size=max(8,min(self.height*.24,self.width*.065))
        self.canvas.after.clear()
        cx=self.x+self.width*.145; cy=self.center_y; u=min(self.height*.29,self.width*.095)
        with self.canvas.after:
            # Consistent framed pictogram area; each icon is drawn as geometry,
            # never as a font glyph (so Android fonts cannot substitute a drifter).
            Color(.075,.105,.085,.98); Ellipse(pos=(cx-u*1.22,cy-u*1.22),size=(u*2.44,u*2.44))
            Color(.78,.62,.36,1); Line(circle=(cx,cy,u*1.18),width=max(1,u*.075))
            Color(.96,.84,.59,1)
            k=self.icon_kind
            if k in ('health','max_health','medkit'):
                if k=='medkit':
                    RoundedRectangle(pos=(cx-u*.72,cy-u*.56),size=(u*1.44,u*1.12),radius=[u*.12])
                    Color(.20,.42,.29,1); Rectangle(pos=(cx-u*.13,cy-u*.39),size=(u*.26,u*.78)); Rectangle(pos=(cx-u*.39,cy-u*.13),size=(u*.78,u*.26))
                else:
                    Line(points=[cx,cy-u*.66,cx-u*.72,cy+u*.02,cx-u*.62,cy+u*.48,cx-u*.28,cy+u*.58,cx,cy+u*.30,cx+u*.28,cy+u*.58,cx+u*.62,cy+u*.48,cx+u*.72,cy+u*.02,cx,cy-u*.66],width=max(2,u*.18),close=True)
                    if k=='max_health':
                        Line(points=[cx-u*.9,cy,cx+u*.9,cy],width=max(2,u*.12))
            elif k=='armor':
                Line(points=[cx,cy+u*.82,cx-u*.68,cy+u*.48,cx-u*.58,cy-u*.35,cx,cy-u*.78,cx+u*.58,cy-u*.35,cx+u*.68,cy+u*.48,cx,cy+u*.82],width=max(2,u*.18),close=True)
                Line(points=[cx,cy+u*.45,cx,cy-u*.42],width=max(1,u*.10))
            elif k in ('sword','bow','dash'):
                if k=='sword':
                    Line(points=[cx-u*.55,cy-u*.62,cx+u*.48,cy+u*.60],width=max(3,u*.19)); Line(points=[cx-u*.72,cy-u*.12,cx-u*.12,cy-u*.70],width=max(2,u*.16)); Line(points=[cx+u*.18,cy+u*.27,cx+u*.62,cy-u*.10],width=max(2,u*.17))
                elif k=='bow':
                    Line(points=[cx-u*.48,cy-u*.82,cx+u*.28,cy-u*.55,cx+u*.52,cy,cx+u*.28,cy+u*.55,cx-u*.48,cy+u*.82],width=max(2,u*.16)); Line(points=[cx-u*.48,cy-u*.82,cx-u*.48,cy+u*.82],width=max(1,u*.08)); Line(points=[cx-u*.70,cy,cx+u*.78,cy],width=max(2,u*.11))
                else:
                    Line(points=[cx-u*.85,cy+u*.42,cx-u*.15,cy,cx-u*.85,cy-u*.42],width=max(2,u*.17)); Line(points=[cx-u*.10,cy+u*.42,cx+u*.60,cy,cx-u*.10,cy-u*.42],width=max(2,u*.17))
            elif k in ('super','auto','god'):
                if k=='super':
                    Line(points=[cx,cy+u*.86,cx-u*.25,cy+u*.18,cx-u*.72,cy+u*.18,cx-u*.18,cy-u*.12,cx-u*.32,cy-u*.82,cx+u*.28,cy-u*.10,cx+u*.70,cy-u*.10,cx,cy+u*.86],width=max(2,u*.15),close=True)
                elif k=='auto':
                    Line(circle=(cx,cy,u*.65),width=max(2,u*.14)); Line(circle=(cx,cy,u*.28),width=max(2,u*.14)); Ellipse(pos=(cx-u*.10,cy-u*.10),size=(u*.20,u*.20))
                else:
                    Line(points=[cx-u*.85,cy,cx-u*.40,cy+u*.45,cx,cy+u*.62,cx+u*.40,cy+u*.45,cx+u*.85,cy,cx+u*.40,cy-u*.45,cx,cy-u*.62,cx-u*.40,cy-u*.45,cx-u*.85,cy],width=max(2,u*.14),close=True); Ellipse(pos=(cx-u*.16,cy-u*.16),size=(u*.32,u*.32))
            elif k in ('ammo','scrap','crate','clear'):
                if k=='ammo':
                    RoundedRectangle(pos=(cx-u*.25,cy-u*.68),size=(u*.5,u*1.36),radius=[u*.2]); Line(points=[cx-u*.25,cy+u*.35,cx+u*.25,cy+u*.35],width=max(1,u*.10))
                elif k=='scrap':
                    Line(points=[cx-u*.7,cy+u*.35,cx-u*.25,cy+u*.75,cx+u*.2,cy+u*.35,cx+u*.7,cy+u*.65,cx+u*.55,cy-u*.25,cx+u*.1,cy-u*.68,cx-u*.55,cy-u*.3,cx-u*.7,cy+u*.35],width=max(2,u*.14),close=True)
                elif k=='crate':
                    Line(points=[cx-u*.7,cy+u*.45,cx,cy+u*.78,cx+u*.7,cy+u*.45,cx+u*.7,cy-u*.48,cx,cy-u*.78,cx-u*.7,cy-u*.48,cx-u*.7,cy+u*.45],width=max(2,u*.13)); Line(points=[cx,cy+u*.78,cx,cy-u*.78],width=max(2,u*.12)); Line(points=[cx-u*.7,cy+u*.45,cx+u*.7,cy-u*.48],width=max(2,u*.10))
                else:
                    Line(points=[cx-u*.55,cy+u*.55,cx+u*.55,cy-u*.55],width=max(2,u*.17)); Line(points=[cx-u*.55,cy-u*.55,cx+u*.55,cy+u*.55],width=max(2,u*.17))
            elif k in ('swordsman','archer'):
                Ellipse(pos=(cx-u*.23,cy+u*.28),size=(u*.46,u*.46)); Line(points=[cx,cy+u*.25,cx,cy-u*.35],width=max(2,u*.16)); Line(points=[cx,cy+u*.05,cx-u*.42,cy-u*.18],width=max(2,u*.13)); Line(points=[cx,cy-u*.35,cx-u*.30,cy-u*.78],width=max(2,u*.13)); Line(points=[cx,cy-u*.35,cx+u*.30,cy-u*.78],width=max(2,u*.13))
                if k=='archer':
                    Line(points=[cx+u*.38,cy-u*.65,cx+u*.72,cy,cx+u*.38,cy+u*.65],width=max(2,u*.13))
                else:
                    Line(points=[cx+u*.18,cy-u*.05,cx+u*.68,cy+u*.55],width=max(2,u*.15))
            elif k=='world':
                Line(points=[cx-u*.8,cy-u*.5,cx-u*.25,cy+u*.35,cx+u*.05,cy-u*.08,cx+u*.35,cy+u*.35,cx+u*.8,cy-u*.5],width=max(2,u*.15)); Line(points=[cx-u*.8,cy-u*.5,cx+u*.8,cy-u*.5],width=max(2,u*.12))
            else:
                Line(circle=(cx,cy,u*.62),width=max(2,u*.15))


class CreatureModelPreview(Widget):
    """Large field-guide render of the creature's in-game silhouette."""
    def __init__(self, kind='drifter', **kw):
        super().__init__(**kw); self.kind=kind; self.region_index=None
        self.bind(pos=self.draw, size=self.draw); self.draw()
    def set_kind(self, kind): self.kind=kind; self.draw()
    def set_region(self, region_index=None): self.region_index=region_index; self.draw()
    def draw(self, *_):
        self.canvas.clear()
        if self.width < 2 or self.height < 2: return
        species=self.kind
        k=GameView.REGION_ENEMY_DATA.get(species,(species,))[0] if 'GameView' in globals() else species
        # Match the combat renderer's 34x48 / 42x56 / 46x54 / 66x78 / 92x116
        # body proportions, palette, facial marks and species-specific attachments.
        unit=min(self.width/150.0,self.height/190.0)
        sx=self.center_x; sy=self.y+self.height*.12
        bw,bh=(92,116) if k=='boss' else ((66,78) if k=='mini_boss' else ((46,54) if k=='skyrend' else ((42,56) if k in ('deep_drifter','nightmare') else (34,48))))
        palettes={'drifter':(.43,.25,.20,1),'shiver':(.30,.48,.53,1),'bowtorn':(.42,.34,.25,1),
          'deep_drifter':(.27,.20,.18,1),'nightmare':(.25,.10,.29,1),'skyrend':(.12,.48,.52,1),
          'mini_boss':(.34,.18,.12,1),'boss':(.035,.018,.055,1),'hollow_stalker':(.43,.25,.20,1),
          'ember_widow':(.43,.25,.20,1),'pale_oracle':(.43,.25,.20,1),'rift_beast':(.43,.25,.20,1),'crownless':(.43,.25,.20,1)}
        with self.canvas:
            Color(.035,.045,.04,1); RoundedRectangle(pos=self.pos,size=self.size,radius=[10])
            Color(.72,.57,.34,1); Line(rectangle=(self.x+2,self.y+2,self.width-4,self.height-4),width=1.2)
            if k=='mimic':
                region=0 if self.region_index is None else int(self.region_index)%15
                bodies=[(.24,.105,.035),(.16,.23,.12),(.13,.20,.10),(.29,.13,.055),(.18,.17,.15),(.27,.20,.12),(.34,.53,.64),(.32,.10,.045),(.10,.24,.27),(.17,.23,.12),(.29,.20,.12),(.10,.28,.31),(.18,.17,.24),(.25,.08,.20),(.20,.20,.22)]
                trims=[(.72,.39,.10),(.42,.64,.28),(.34,.52,.24),(.78,.39,.15),(.55,.53,.47),(.75,.56,.27),(.82,.96,1.0),(.96,.30,.08),(.24,.75,.80),(.52,.72,.24),(.86,.57,.20),(.31,.92,.92),(.57,.53,.72),(.85,.24,.62),(.70,.68,.62)]
                Color(*bodies[region],1); RoundedRectangle(pos=(sx-43*unit,sy),size=(86*unit,54*unit),radius=[6*unit])
                Color(*trims[region],1); Line(rectangle=(sx-43*unit,sy,86*unit,54*unit),width=3*unit)
                Rectangle(pos=(sx-5*unit,sy),size=(10*unit,51*unit))
                Color(.035,.012,.012,1); RoundedRectangle(pos=(sx-43*unit,sy+48*unit),size=(86*unit,24*unit),radius=[5*unit])
                Color(.96,.84,.59,1)
                for tooth in (-27,-14,0,14,27): Line(points=[sx+tooth*unit,sy+67*unit,sx+(tooth+4)*unit,sy+55*unit],width=3*unit)
                Color(1,.12,.04,1); Ellipse(pos=(sx-22*unit,sy+25*unit),size=(10*unit,10*unit)); Ellipse(pos=(sx+12*unit,sy+25*unit),size=(10*unit,10*unit))
                if region==6:
                    for off in (-30,-15,15,30): Line(points=[sx+off*unit,sy+50*unit,sx+(off-4)*unit,sy+72*unit,sx+(off+4)*unit,sy+54*unit],width=3*unit)
                elif region==11:
                    for off in (-25,0,25): Line(points=[sx+off*unit,sy+50*unit,sx+(off+8)*unit,sy+72*unit,sx+(off+16)*unit,sy+50*unit],width=3*unit)
                return
            if k=='mini_boss':
                region=getattr(self,'region_index',None)
                biome_color=(GameView.REGION_ENEMY_DATA[GameView.REGION_ENEMY_ROSTERS[region][0]][4]
                             if region is not None and 0<=region<len(GameView.REGION_ENEMY_ROSTERS) else (.34,.18,.12,1))
                Color(*biome_color)
            else: Color(*palettes.get(k,palettes['drifter']))
            RoundedRectangle(pos=(sx-bw*.5*unit,sy),size=(bw*unit,bh*unit),radius=[7*unit])
            if k=='boss':
                Color(.035,.018,.055,1); Ellipse(pos=(sx-48*unit,sy+bh*unit-44*unit),size=(96*unit,58*unit))
                Color(.20,.08,.24,1); Line(points=[sx-32*unit,sy+bh*unit-18*unit,sx-58*unit,sy+bh*unit+30*unit,sx-18*unit,sy+bh*unit+12*unit],width=8*unit)
                Line(points=[sx+32*unit,sy+bh*unit-18*unit,sx+58*unit,sy+bh*unit+30*unit,sx+18*unit,sy+bh*unit+12*unit],width=8*unit)
                Color(.95,.12,.38,1); Ellipse(pos=(sx-22*unit,sy+72*unit),size=(13*unit,13*unit)); Ellipse(pos=(sx+9*unit,sy+72*unit),size=(13*unit,13*unit))
                Color(.55,.18,.68,1); Line(points=[sx-35*unit,sy+42*unit,sx-48*unit,sy+4*unit,sx-18*unit,sy+15*unit],width=6*unit); Line(points=[sx+35*unit,sy+42*unit,sx+48*unit,sy+4*unit,sx+18*unit,sy+15*unit],width=6*unit)
            elif k=='mini_boss':
                region=getattr(self,'region_index',None)
                biome_color=(GameView.REGION_ENEMY_DATA[GameView.REGION_ENEMY_ROSTERS[region][0]][4]
                             if region is not None and 0<=region<len(GameView.REGION_ENEMY_ROSTERS) else (.34,.18,.12,1))
                Color(max(.025,biome_color[0]*.30),max(.025,biome_color[1]*.30),max(.025,biome_color[2]*.30),1)
                Ellipse(pos=(sx-34*unit,sy+bh*unit-28*unit),size=(68*unit,38*unit))
                Color(max(.06,biome_color[0]*.55),max(.06,biome_color[1]*.55),max(.06,biome_color[2]*.55),1)
                Line(points=[sx-22*unit,sy+bh*unit-8*unit,sx-42*unit,sy+bh*unit+24*unit,sx-10*unit,sy+bh*unit+9*unit],width=7*unit); Line(points=[sx+22*unit,sy+bh*unit-8*unit,sx+42*unit,sy+bh*unit+24*unit,sx+10*unit,sy+bh*unit+9*unit],width=7*unit)
                eye=(.98,.65,.22,1) if region in (1,8,9) else (.98,.34,.12,1)
                Color(*eye); Ellipse(pos=(sx-15*unit,sy+43*unit),size=(11*unit,11*unit)); Ellipse(pos=(sx+4*unit,sy+43*unit),size=(11*unit,11*unit))
                Color(*biome_color); Line(points=[sx-19*unit,sy+bh*unit-7*unit,sx-30*unit,sy+bh*unit+12*unit,sx-9*unit,sy+bh*unit+3*unit],width=4*unit); Line(points=[sx+19*unit,sy+bh*unit-7*unit,sx+30*unit,sy+bh*unit+12*unit,sx+9*unit,sy+bh*unit+3*unit],width=4*unit)
                Color(1,.82,.22,1); Line(points=[sx,sy+bh*unit+18*unit,sx-9*unit,sy+bh*unit+34*unit,sx,sy+bh*unit+28*unit,sx+9*unit,sy+bh*unit+34*unit,sx,sy+bh*unit+18*unit],width=3*unit)
            elif k=='skyrend':
                Color(.10,.30,.34,1); Line(points=[sx-15*unit,sy+28*unit,sx-42*unit,sy+48*unit,sx-24*unit,sy+13*unit],width=7*unit); Line(points=[sx+15*unit,sy+28*unit,sx+42*unit,sy+48*unit,sx+24*unit,sy+13*unit],width=7*unit)
                Color(.35,.95,.94,1); Ellipse(pos=(sx-12*unit,sy+32*unit),size=(8*unit,8*unit)); Ellipse(pos=(sx+4*unit,sy+32*unit),size=(8*unit,8*unit))
            elif k=='bowtorn':
                Color(.16,.12,.10,1); Ellipse(pos=(sx-13*unit,sy+bh*unit-12*unit),size=(26*unit,20*unit))
                Color(.72,.58,.35,1); Line(points=[sx+8*unit,sy+18*unit,sx+28*unit,sy+43*unit],width=2*unit); Line(points=[sx+28*unit,sy+43*unit,sx+8*unit,sy+18*unit],width=1.5*unit)
            elif k=='shiver':
                Color(.70,.91,.96,1); Line(points=[sx-10*unit,sy+bh*unit-4*unit,sx-20*unit,sy+bh*unit+13*unit,sx-5*unit,sy+bh*unit+6*unit],width=3*unit); Line(points=[sx+10*unit,sy+bh*unit-4*unit,sx+20*unit,sy+bh*unit+13*unit,sx+5*unit,sy+bh*unit+6*unit],width=3*unit)
                Color(.12,.82,.96,1); Ellipse(pos=(sx-10*unit,sy+31*unit),size=(7*unit,7*unit)); Ellipse(pos=(sx+3*unit,sy+31*unit),size=(7*unit,7*unit))
            elif k=='deep_drifter':
                Color(.12,.10,.09,1); Ellipse(pos=(sx-21*unit,sy+bh*unit-18*unit),size=(42*unit,24*unit)); Color(.75,.35,.18,1); Ellipse(pos=(sx-11*unit,sy+35*unit),size=(7*unit,7*unit)); Ellipse(pos=(sx+5*unit,sy+35*unit),size=(7*unit,7*unit))
                Color(.55,.22,.12,1); Line(points=[sx-17*unit,sy+18*unit,sx-27*unit,sy+5*unit,sx-13*unit,sy+9*unit],width=4*unit); Line(points=[sx+17*unit,sy+18*unit,sx+27*unit,sy+5*unit,sx+13*unit,sy+9*unit],width=4*unit)
            elif k=='nightmare':
                Color(.10,.035,.13,1); Line(points=[sx-12*unit,sy+bh*unit-7*unit,sx-23*unit,sy+bh*unit+13*unit,sx-5*unit,sy+bh*unit+4*unit],width=3*unit); Line(points=[sx+12*unit,sy+bh*unit-7*unit,sx+23*unit,sy+bh*unit+13*unit,sx+5*unit,sy+bh*unit+4*unit],width=3*unit)
                Color(.95,.18,.42,1); Ellipse(pos=(sx-10*unit,sy+36*unit),size=(6*unit,6*unit)); Ellipse(pos=(sx+4*unit,sy+36*unit),size=(6*unit,6*unit))
            else:
                Color(.16,.12,.10,1); Ellipse(pos=(sx-13*unit,sy+bh*unit-15*unit),size=(26*unit,18*unit)); Color(.83,.56,.31,1); Ellipse(pos=(sx-9*unit,sy+31*unit),size=(6*unit,6*unit)); Ellipse(pos=(sx+3*unit,sy+31*unit),size=(6*unit,6*unit))
            # Small identity marks make each new regional species recognizable while
            # keeping the old, compact creature silhouettes as the foundation.
            if species in GameView.REGION_ENEMY_DATA:
                seed=sum((i+1)*ord(ch) for i,ch in enumerate(species)); accent=GameView.REGION_ENEMY_DATA[species][4]
                Color(max(.08,accent[0]*.72),max(.08,accent[1]*.72),max(.08,accent[2]*.72),1)
                if seed%4==0:  # short brow horns
                    Line(points=[sx-9*unit,sy+bh*unit-5*unit,sx-17*unit,sy+bh*unit+7*unit,sx-4*unit,sy+bh*unit+2*unit],width=2.5*unit)
                    Line(points=[sx+9*unit,sy+bh*unit-5*unit,sx+17*unit,sy+bh*unit+7*unit,sx+4*unit,sy+bh*unit+2*unit],width=2.5*unit)
                elif seed%4==1:  # back plates
                    for j in range(3):
                        xx=sx+(-8+j*8)*unit; yy=sy+(bh-8+j%2*3)*unit
                        Line(points=[xx-4*unit,yy,xx,yy+8*unit,xx+4*unit,yy],width=2.2*unit)
                elif seed%4==2:  # shoulder spines
                    Line(points=[sx-14*unit,sy+bh*.62*unit,sx-23*unit,sy+bh*.78*unit],width=2.5*unit)
                    Line(points=[sx+14*unit,sy+bh*.62*unit,sx+23*unit,sy+bh*.78*unit],width=2.5*unit)
                else:  # forehead crest
                    Line(points=[sx,sy+bh*unit-2*unit,sx-4*unit,sy+bh*unit+9*unit,sx+4*unit,sy+bh*unit+9*unit,sx,sy+bh*unit-2*unit],width=2.5*unit)
            # Health bar is part of the in-game enemy sprite; in the dossier it is shown full.
            Color(.08,.02,.02,1); Rectangle(pos=(sx-22*unit,sy+bh*unit+7*unit),size=(44*unit,4*unit))
            Color(.85,.18,.12,1); Rectangle(pos=(sx-22*unit,sy+bh*unit+7*unit),size=(44*unit,4*unit))


class LocalRoomService:
    """Small LAN room-discovery and lobby handshake service (no internet required)."""
    DISCOVERY_PORT = 38571
    LOBBY_PORT = 38572

    def __init__(self, on_rooms=None, on_status=None):
        self.on_rooms = on_rooms
        self.on_status = on_status
        self.stop_event = threading.Event()
        self.udp_thread = None
        self.tcp_thread = None
        self.hosting = False
        self.room_name = 'ASHFALL ROOM'
        self.mode = 'campaign'
        self.rooms = {}
        self.peer = None; self.peer_lock = threading.Lock(); self.send_lock = threading.Lock(); self.net_role = None
        self.udp_server = None; self.tcp_server = None; self.last_host_error = ''
        self.latest_state = None; self.peer_input = {}; self.net_seq = 0
        self.peer_nick = 'PLAYER 2'; self.lobby_ready = False; self.remote_mode = 'campaign'

    @staticmethod
    def local_ip(target='8.8.8.8'):
        """Best-effort LAN IP lookup; never let Android interface probing crash the UI."""
        probe = None
        try:
            if fcntl is not None and hasattr(socket, 'if_nameindex'):
                candidates = []
                try:
                    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                    interfaces = socket.if_nameindex()
                except Exception:
                    interfaces = []
                for _, name in interfaces:
                    try:
                        request = struct.pack('256s', name.encode('utf-8')[:15])
                        result = fcntl.ioctl(probe.fileno(), 0x8915, request)
                        ip = socket.inet_ntoa(result[20:24])
                        if ip.startswith(('10.', '192.168.', '172.')) and not ip.startswith('127.'):
                            hint = name.lower()
                            priority = 0 if any(key in hint for key in ('wlan', 'wifi', 'ap', 'softap')) else 1
                            candidates.append((priority, 0 if ip.startswith('192.168.') else 1, ip))
                    except Exception:
                        continue
                if candidates:
                    candidates.sort()
                    return candidates[0][2]
        except Exception:
            logging.exception('LAN interface lookup failed; trying route lookup')
        finally:
            if probe is not None:
                try: probe.close()
                except Exception: pass
        sock = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.settimeout(1.0)
            sock.connect((target, 80))
            address = sock.getsockname()[0]
            return address if address else '127.0.0.1'
        except Exception:
            return '127.0.0.1'
        finally:
            if sock is not None:
                try: sock.close()
                except Exception: pass

    def _status(self, message):
        if self.on_status:
            Clock.schedule_once(lambda _dt, m=message: self.on_status(m), 0)

    def start_host(self, mode, room_name='ASHFALL ROOM', nick='HOST'):
        """Bind both LAN services before reporting success to the UI."""
        self.stop()
        self.stop_event = threading.Event()
        udp = tcp = None
        try:
            udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            udp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            udp.bind(('', self.DISCOVERY_PORT))
            udp.settimeout(.5)

            tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            tcp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            tcp.bind(('', self.LOBBY_PORT))
            tcp.listen(1)
            tcp.settimeout(.5)
        except Exception as exc:
            self.last_host_error = str(exc)
            for sock in (udp, tcp):
                if sock is not None:
                    try: sock.close()
                    except Exception: pass
            self.hosting = False
            self._status('COULD NOT HOST ROOM: ' + self.last_host_error)
            logging.exception('HOST_START_FAILED')
            return False

        self.hosting = True
        self.mode = str(mode)
        self.room_name = str(room_name)[:40] or 'ASHFALL ROOM'
        self.local_nick = str(nick)[:16] or 'HOST'
        self.last_host_error = ''
        self.udp_server, self.tcp_server = udp, tcp
        try:
            self.udp_thread = threading.Thread(target=self._host_discovery_loop, args=(udp,), daemon=True)
            self.tcp_thread = threading.Thread(target=self._host_lobby_loop, args=(tcp,), daemon=True)
            self.udp_thread.start()
            self.tcp_thread.start()
        except Exception as exc:
            self.last_host_error = str(exc)
            self.stop()
            self._status('COULD NOT HOST ROOM: ' + self.last_host_error)
            logging.exception('HOST_THREAD_START_FAILED')
            return False
        self._status('ROOM CREATED — WAITING FOR PLAYER')
        return True

    def _host_discovery_loop(self, sock=None):
        owned = sock is None
        if sock is None:
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind(('', self.DISCOVERY_PORT))
                sock.settimeout(.5)
            except Exception as exc:
                self._status('LAN DISCOVERY ERROR: ' + str(exc))
                if sock is not None:
                    try: sock.close()
                    except Exception: pass
                return
        try:
            while not self.stop_event.is_set():
                try:
                    data, addr = sock.recvfrom(1024)
                    if data.startswith(b'ASHFALL_FIND'):
                        ip = self.local_ip(addr[0])
                        packet = {'protocol': 2, 'name': self.room_name, 'mode': self.mode,
                                  'players': 1, 'max_players': 2,
                                  'ip': ip, 'port': self.LOBBY_PORT,
                                  'stamp': int(time.time())}
                        sock.sendto(json.dumps(packet).encode('utf-8'), addr)
                except socket.timeout:
                    continue
                except OSError:
                    break
                except Exception:
                    logging.exception('LAN_DISCOVERY_PACKET_FAILED')
        except Exception as exc:
            self._status('LAN DISCOVERY ERROR: ' + str(exc))
            logging.exception('LAN_DISCOVERY_LOOP_FAILED')
        finally:
            try: sock.close()
            except Exception: pass
            if self.udp_server is sock: self.udp_server = None

    def _host_lobby_loop(self, server=None):
        if server is None:
            try:
                server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                server.bind(('', self.LOBBY_PORT))
                server.listen(1)
                server.settimeout(.5)
            except Exception as exc:
                self._status('LOBBY ERROR: ' + str(exc))
                logging.exception('LOBBY_SOCKET_START_FAILED')
                if server is not None:
                    try: server.close()
                    except Exception: pass
                return
        try:
            while not self.stop_event.is_set():
                try:
                    conn, addr = server.accept()
                    with self.peer_lock:
                        if self.peer is not None:
                            conn.close()
                            continue
                        self.peer = conn
                    conn.settimeout(.5)
                    self.net_role = 'host'
                    conn.sendall((json.dumps({'type':'welcome','protocol':2,'mode':self.mode,'nick':'HOST'})+'\n').encode())
                    self._status('PLAYER CONNECTED — CHECKING PLAYER...')
                    threading.Thread(target=self._peer_reader,args=(conn,),daemon=True).start()
                except socket.timeout:
                    continue
                except OSError:
                    break
        except Exception as exc:
            self._status('LOBBY ERROR: ' + str(exc))
            logging.exception('HOST_LOBBY_LOOP_FAILED')
        finally:
            try: server.close()
            except Exception: pass
            if self.tcp_server is server: self.tcp_server = None

    def _peer_reader(self, conn):
        buf=b''
        try:
            while not self.stop_event.is_set():
                try: data=conn.recv(4096)
                except socket.timeout: continue
                if not data: break
                buf+=data
                while b'\n' in buf:
                    line,buf=buf.split(b'\n',1)
                    try:
                        msg=json.loads(line.decode('utf-8'))
                        if msg.get('type')=='hello' and self.hosting:
                            self.peer_nick=str(msg.get('nick','PLAYER 2'))[:16] or 'PLAYER 2'
                            self.lobby_ready=True
                            self.send({'type':'start','mode':self.mode,'host_nick':self.local_nick,'peer_nick':self.peer_nick})
                            self._status('PLAYER_READY:'+self.peer_nick)
                        elif msg.get('type')=='welcome':
                            self.remote_mode=str(msg.get('mode','campaign'))
                        elif msg.get('type')=='start':
                            self.remote_mode=str(msg.get('mode','campaign'))
                            self.peer_nick=str(msg.get('host_nick','HOST'))
                            self.lobby_ready=True
                            self._status('MATCH_READY:'+self.peer_nick)
                        elif msg.get('type')=='input': self.peer_input=msg
                        elif msg.get('type') in ('state','snapshot'): self.latest_state=msg
                    except Exception: pass
        except OSError: pass
        finally:
            with self.peer_lock:
                if self.peer is conn:
                    self.peer=None
                    self.peer_input={}
            try: conn.close()
            except Exception: pass
            self._status('PLAYER DISCONNECTED')

    def send(self, payload):
        raw=(json.dumps(payload,separators=(',',':'))+'\n').encode('utf-8')
        with self.peer_lock: conn=self.peer
        if conn is None: return False
        try:
            with self.send_lock:
                with self.peer_lock:
                    if self.peer is not conn: return False
                conn.sendall(raw)
            return True
        except OSError:
            with self.peer_lock:
                if self.peer is conn: self.peer=None
            return False

    def search(self, duration=4.0):
        self.stop()
        self.stop_event = threading.Event()
        self.hosting = False
        threading.Thread(target=self._search_loop, args=(duration,), daemon=True).start()

    def _search_loop(self, duration):
        found = {}
        sock = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.settimeout(.20)
            local = self.local_ip()
            broadcasts = {'255.255.255.255'}
            # Most Android hotspot/Wi-Fi LANs use /24. Sending to both the
            # limited and subnet broadcast is more reliable than one global
            # broadcast, which some access points silently drop.
            try:
                octets = local.split('.')
                if len(octets) == 4 and local != '127.0.0.1':
                    broadcasts.add('.'.join(octets[:3] + ['255']))
            except Exception:
                pass
            end = time.time() + duration
            next_ping = 0.0
            while time.time() < end and not self.stop_event.is_set():
                now = time.time()
                if now >= next_ping:
                    for address in broadcasts:
                        try: sock.sendto(b'ASHFALL_FIND_V2', (address, self.DISCOVERY_PORT))
                        except OSError: pass
                    next_ping = now + .55
                try:
                    data, addr = sock.recvfrom(2048)
                    room = json.loads(data.decode('utf-8'))
                    if room.get('ip') and room.get('port') and int(room.get('protocol', 2)) == 2:
                        found[room['ip'] + ':' + str(room['port'])] = room
                except socket.timeout:
                    continue
                except Exception:
                    continue
        except OSError as exc:
            self._status('SEARCH ERROR: ' + str(exc))
        finally:
            if sock is not None:
                try: sock.close()
                except Exception: pass
        self.rooms = found
        if self.on_rooms:
            Clock.schedule_once(lambda _dt, rooms=list(found.values()): self.on_rooms(rooms), 0)

    def join(self, room, nick='PLAYER 2'):
        # A previous menu/search screen calls stop(), which sets its event.
        # Always create a fresh session event before starting the client worker.
        self.stop()
        self.stop_event = threading.Event()
        self.hosting = False
        self.peer_input = {}; self.latest_state = None; self.lobby_ready = False
        def worker():
            sock = None
            try:
                sock=socket.create_connection((room['ip'],int(room['port'])),timeout=8.0)
                if self.stop_event.is_set():
                    sock.close()
                    return
                sock.settimeout(.5)
                with self.peer_lock: self.peer=sock
                self.net_role='client'; self.lobby_ready=False
                sock.sendall((json.dumps({'type':'hello','nick':str(nick)[:16]})+'\n').encode('utf-8'))
                self._status('CONNECTED — WAITING IN SAFE LOBBY')
                threading.Thread(target=self._peer_reader,args=(sock,),daemon=True).start()
            except Exception as exc:
                if sock is not None:
                    try: sock.close()
                    except Exception: pass
                if not self.stop_event.is_set():
                    self._status('COULD NOT JOIN ROOM: '+str(exc))
        threading.Thread(target=worker,daemon=True).start()

    def join_ip(self, ip, port=38572, nick='PLAYER 2'):
        ip=str(ip).strip()
        if not ip: self._status('ENTER HOST IP ADDRESS'); return
        self.join({'ip':ip,'port':int(port),'name':'DIRECT IP ROOM'},nick)

    def stop(self):
        if hasattr(self, 'stop_event'):
            self.stop_event.set()
        self.hosting = False
        with self.peer_lock:
            peer=self.peer; self.peer=None
        for sock_name in ('udp_server', 'tcp_server'):
            sock=getattr(self, sock_name, None)
            setattr(self, sock_name, None)
            if sock is not None:
                try: sock.close()
                except Exception: pass
        if peer:
            try: peer.shutdown(socket.SHUT_RDWR)
            except Exception: pass
            try: peer.close()
            except Exception: pass
        self.net_role=None; self.latest_state=None; self.peer_input={}; self.lobby_ready=False


# Procedural per-level creature catalogue: 3 genuinely separate species per level.
# All names, combat records and visual seeds are deterministic across launches.
_SPECIES_PREFIX = ("Ash", "Briar", "Gloom", "Mire", "Thorn", "Cinder", "Hollow", "Frost", "Grave", "Rift", "Moss", "Iron", "Dusk", "Crystal", "Warden", "Sable", "Umbral", "Rot", "Flint", "Veil")
_SPECIES_CORE = ("maw", "stalker", "crawler", "howler", "lurker", "reaver", "skitter", "mauler", "oracle", "prowler", "sentinel", "wraith", "burrower", "shardling", "devourer", "watcher", "strider", "biter", "harrier", "weaver")
_SPECIES_SUFFIX = ("ling", "born", "kin", "fang", "hide", "caller", "claw", "bound", "spawn", "heart", "shade", "shell", "thorn", "wing", "walker", "seeker", "breaker", "drake", "monger", "fiend")
_ARCHETYPE_CYCLE = ("drifter", "shiver", "bowtorn", "deep_drifter", "nightmare", "skyrend")
def _build_level_species_catalog():
    catalog = {}; rosters = []
    for level in range(1, 151):
        region = (level - 1) // 10
        roster = []
        for slot in range(3):
            n = (level - 1) * 3 + slot
            name = "%s_%s_%s_L%03d" % (_SPECIES_PREFIX[(n*7+region*3)%len(_SPECIES_PREFIX)].lower(), _SPECIES_CORE[(n*11+slot*3)%len(_SPECIES_CORE)], _SPECIES_SUFFIX[(n*13+region)%len(_SPECIES_SUFFIX)], level)
            archetype = _ARCHETYPE_CYCLE[(slot + region) % len(_ARCHETYPE_CYCLE)]
            hp = 3 + region + slot + level // 18
            speed = (64, 112, 82, 48, 96, 126)[_ARCHETYPE_CYCLE.index(archetype)] + region*2 + slot*4
            damage = 10 + region*2 + slot*3 + level//25
            # Deterministic species identity drives a distinct palette and silhouette.
            seed = sum((i+1)*ord(ch) for i,ch in enumerate(name))
            base_palette=((.38,.25,.19),(.26,.46,.39),(.43,.32,.22),(.25,.22,.31),(.30,.14,.34),(.12,.43,.48))[_ARCHETYPE_CYCLE.index(archetype)]
            palette=tuple(clamp(base_palette[c]+(((seed>>(c*5))%17)-8)/100.0,.08,.82) for c in range(3))+(1,)
            catalog[name] = (archetype, hp, speed, damage, palette)
            roster.append(name)
        rosters.append(roster)
    return catalog, rosters

class GameView(Widget):
    def __init__(self, save_path=None, **kw):
        super().__init__(**kw)
        self.save_path=save_path; self.save_enabled=False; self.paused=True; self.sandbox_mode=False; self.sandbox_invincible=False
        self.level=1; self.max_levels=150; self.difficulty='normal'; self.hardcore=False; self.max_health=100; self.health=100; self.armor_level=0; self.dash_damage=3; self.supercharge_unlocked=False; self.auto_attack_unlocked=False; self.auto_attack_enabled=False; self.bow_charge_t=0.0; self.bow_charge_fired=False; self.medkits=2; self.ammo=40; self.scrap=0; self.kills=0
        self.weapon='sword'; self.sword_damage=2; self.bow_damage=2; self.bow_speed=820
        self.boss_warnings=[]; self.boss_strikes=[]
        self.dead=False; self.hardcore_death_handled=False; self.won=False; self.in_shop=False; self.final_shop_battle=False; self.merchant_return_t=0.; self.merchant_returned=False; self.med_use_t=0.; self.fire_held=False; self.hit_held=False
        self.move=[0.,0.]; self.aim=[1.,0.]; self.aim_local=[1.,0.]; self.facing=1
        self.px=100.; self.py=72.; self.vx=0.; self.vy=0.; self.grounded=False; self.jump_latched=False; self.jump_count=0; self.drop_through_t=0.0; self.drop_platform_top=None
        self.camera=0.; self.menu_preview=False; self.menu_camera_t=0.0; self.boss_intro=None; self.dash_cd=0.; self.dash_t=0.; self.dash_serial=0; self.dash_dir=1; self.attack_cd=0.; self.fire_cd=0.; self.invuln=0.
        self.message='CLEAR THE CHAMBER'; self.msg_t=3.; self.world_time=0.; self.swing_t=0.; self.projectiles=[]; self.enemy_projectiles=[]; self.enemies=[]; self.pickups=[]; self.crates=[]; self.combo_count=0; self.combo_timer=0.0
        self.portal_activated=False; self.clear_crates_spawned=False
        self.platforms=[]; self.world_w=2600.; self.bestiary_seen=set(); self.bestiary_counts={}; self.boss_defeated_ids=set(); self.companion_tokens=0; self.companion_level=1; self.companions=[]; self.make_level()
        self.portal_hint=Label(text='УДАРЬ, ЧТОБЫ ПРОЙТИ',bold=True,color=(1,.88,.48,1),outline_color=(.08,.035,.01,1),outline_width=2,font_size='18sp',halign='center',valign='middle',size_hint=(None,None))
        self.add_widget(self.portal_hint); self.portal_hint.opacity=0
        Clock.schedule_interval(self.update,1/30)
        # Rendering is deliberately capped at 20 FPS separately from 30 Hz simulation.
        # Rebuilding the full Kivy canvas too often overloaded Android/Pydroid devices.
        Clock.schedule_interval(self.render_frame,1/20)
    def say(self,s): self.message=s; self.msg_t=2.0
    def add_scrap(self, amount):
        self.scrap=min(300, self.scrap+max(0,int(amount)))
    REGION_NAMES = [
        'PLAINS', 'MARSH', 'DARK FOREST', 'THORN THICKET',
        'UNDERGROUND', 'ABANDONED MINE', 'FROSTBOUND FIELDS', 'ASHEN PLAINS',
        'FLOODED RUINS', 'ROTTING BOG', 'WASTELAND', 'CRYSTAL CAVERNS',
        'CURSED GRAVEYARD', 'DEMONIC FRONTIER', 'CURSED FORTRESS'
    ]
    REGION_FEATURES = {
        0: 'OPEN GROUND', 1: 'MUD POOLS SLOW MOVEMENT', 2: 'DENSE FOREST AMBUSHES',
        3: 'THORN PATCHES DAMAGE', 4: 'CAVE NARROWS', 5: 'FALLING ROCK ZONES',
        6: 'SLIPPERY ICE', 7: 'FIRE VENTS', 8: 'WATER POOLS SLOW MOVEMENT',
        9: 'POISON MIRES', 10: 'SCORCHED GROUND', 11: 'CRYSTAL SPIKES',
        12: 'RESTLESS GRAVES', 13: 'RIFT ZONES', 14: 'CURSED FORTIFICATIONS'
    }
    REGION_BOSSES = [
        'THE FIELD WARDEN', 'THE MARSH HAG', 'THE HOLLOW TREANT',
        'THE THORN MATRIARCH', 'THE DEEP SENTINEL', 'THE IRON BURROWER',
        'THE FROST COLOSSUS', 'THE CINDER BEHEMOTH', 'THE DROWNED KING',
        'THE ROTBLOOM', 'THE ASHEN TYRANT', 'THE CRYSTAL ORACLE',
        'THE GRAVEKEEPER', 'THE RIFT DEVOURER', 'THE FORTRESS REGENT'
    ]

    # Every biome has its own creature roster. "kind" selects a proven combat
    # archetype; "species" gives the creature its region-specific identity.
    REGION_ENEMY_ROSTERS = [
        ['field_scrapper','reed_crawler'],                 # Plains
        ['marsh_warden','bog_skitter','fen_biter'],       # Marsh
        ['bark_stalker','moss_howler','root_snapper'],    # Dark Forest
        ['thornling','briar_archer','bramble_hulk'],      # Thorn Thicket
        ['cave_lurker','stone_mauler','echo_bat'],        # Underground
        ['mine_raider','ore_thrower','tunnel brute'],     # Abandoned Mine
        ['frost_runner','ice_shardling','white_howler'],  # Frostbound Fields
        ['cinderling','ash_thrower','coal_mauler'],       # Ashen Plains
        ['drowned_scout','ruin_archer','tide_stalker'],   # Flooded Ruins
        ['rot_mite','plague_shooter','mire_brute'],       # Rotting Bog
        ['waste_hound','dust_archer','sun_crawler'],      # Wasteland
        ['crystal_skitter','prism_shooter','geode_guard'],# Crystal Caverns
        ['grave_thrall','bone_archer','crypt_howler'],    # Cursed Graveyard
        ['riftling','void_shooter','rift_hunter'],        # Demonic Frontier
        ['fortress_guard','siege_archer','iron_reaver']   # Cursed Fortress
    ]
    # species: (combat archetype, base HP, speed, damage, color)
    REGION_ENEMY_DATA = {
        'field_scrapper':('drifter',3,66,12,(.48,.29,.19,1)),
        'reed_crawler':('shiver',3,92,11,(.39,.47,.29,1)),
        'marsh_warden':('bowtorn',5,112,15,(.24,.43,.29,1)),
        'bog_skitter':('drifter',3,148,12,(.31,.53,.34,1)),
        'fen_biter':('deep_drifter',6,78,18,(.19,.31,.23,1)),
        'bark_stalker':('drifter',5,88,16,(.27,.35,.19,1)),
        'moss_howler':('shiver',4,104,15,(.31,.43,.25,1)),
        'root_snapper':('deep_drifter',7,52,22,(.34,.25,.16,1)),
        'thornling':('drifter',5,116,17,(.42,.27,.20,1)),
        'briar_archer':('bowtorn',5,58,18,(.38,.26,.23,1)),
        'bramble_hulk':('deep_drifter',9,46,25,(.29,.22,.15,1)),
        'cave_lurker':('nightmare',6,90,18,(.25,.18,.31,1)),
        'stone_mauler':('deep_drifter',9,48,25,(.31,.30,.29,1)),
        'echo_bat':('skyrend',4,132,14,(.38,.32,.55,1)),
        'mine_raider':('drifter',6,84,18,(.40,.29,.19,1)),
        'ore_thrower':('bowtorn',6,62,20,(.48,.37,.22,1)),
        'tunnel brute':('deep_drifter',10,42,27,(.28,.25,.22,1)),
        'frost_runner':('shiver',5,150,17,(.48,.70,.78,1)),
        'ice_shardling':('bowtorn',4,68,17,(.40,.74,.85,1)),
        'white_howler':('nightmare',7,82,21,(.30,.42,.55,1)),
        'cinderling':('drifter',5,106,17,(.58,.27,.12,1)),
        'ash_thrower':('bowtorn',6,62,20,(.46,.24,.17,1)),
        'coal_mauler':('deep_drifter',9,48,26,(.26,.19,.16,1)),
        'drowned_scout':('shiver',6,118,18,(.18,.40,.48,1)),
        'ruin_archer':('bowtorn',6,62,19,(.25,.42,.45,1)),
        'tide_stalker':('skyrend',6,106,19,(.15,.35,.43,1)),
        'rot_mite':('drifter',7,124,19,(.34,.40,.18,1)),
        'plague_shooter':('bowtorn',7,58,22,(.39,.47,.19,1)),
        'mire_brute':('deep_drifter',10,45,28,(.23,.29,.16,1)),
        'waste_hound':('nightmare',8,104,22,(.49,.34,.18,1)),
        'dust_archer':('bowtorn',7,66,22,(.52,.40,.25,1)),
        'sun_crawler':('drifter',7,130,20,(.55,.38,.16,1)),
        'crystal_skitter':('skyrend',7,142,21,(.24,.60,.65,1)),
        'prism_shooter':('bowtorn',8,66,24,(.34,.58,.72,1)),
        'geode_guard':('deep_drifter',11,44,30,(.27,.38,.48,1)),
        'grave_thrall':('nightmare',8,96,23,(.34,.29,.39,1)),
        'bone_archer':('bowtorn',8,60,24,(.54,.50,.42,1)),
        'crypt_howler':('shiver',8,112,22,(.31,.27,.42,1)),
        'riftling':('skyrend',9,138,25,(.45,.19,.56,1)),
        'void_shooter':('bowtorn',9,64,26,(.31,.16,.43,1)),
        'rift_hunter':('nightmare',10,108,27,(.39,.15,.46,1)),
        'fortress_guard':('deep_drifter',11,54,30,(.36,.34,.32,1)),
        'siege_archer':('bowtorn',10,58,28,(.48,.30,.27,1)),
        'iron_reaver':('nightmare',12,82,32,(.25,.23,.24,1))
    }
    # The 15 legacy regional names remain readable in old saves, while campaign
    # spawning now uses 450 level-exclusive identities (three per level).
    LEVEL_SPECIES_DATA, LEVEL_ENEMY_ROSTERS = _build_level_species_catalog()
    REGION_ENEMY_DATA.update(LEVEL_SPECIES_DATA)
    def region_index(self, level=None):
        lv=self.level if level is None else level
        return min(14, max(0, (max(1, min(150, int(lv)))-1)//10))
    def stage_name(self, level=None):
        lv=self.level if level is None else level
        if lv>=150: return 'FINAL ARENA'
        return self.REGION_NAMES[self.region_index(lv)]
    def make_level(self):
        self.map_style=self.region_index(self.level)
        diff={'easy':(0.82,0.82,0.82),'normal':(1.0,1.0,1.0),'hard':(1.35,1.45,1.35),'impossible':(1.75,2.0,1.8)}.get(self.difficulty,(1.0,1.0,1.0))
        enemy_count_scale, enemy_hp_scale, enemy_damage_scale=diff
        self.stage=self.map_style
        stage=self.stage
        if self.level>=150:
            # Final arena: retain the unique Fortress Regent and add its regional
            # champion so the final location follows the two-boss level rule.
            self.final_shop_battle=True; self.in_shop=False
            self.final_boss_defeated=False
            self.world_w=1800
            self.platforms=[(0,0,self.world_w,72)]
            self.px=130; self.py=72; self.vx=self.vy=0; self.camera=0
            self.enemies=[]; self.pickups=[]; self.crates=[]; self.projectiles=[]; self.enemy_projectiles=[]; self.boss_warnings=[]; self.boss_strikes=[]
            self.portal_activated=False; self.clear_crates_spawned=False
            # The Regent is the true endgame encounter: a large health pool
            # gives its two phases and layered attack patterns room to matter.
            final_hp=int(round(1000*enemy_hp_scale))
            self.enemies.append({'x':1450.,'y':72.,'vx':0.,'vy':0.,'grounded':True,
                'jump_cd':1.0,'hp':final_hp,'max':final_hp,'kind':'boss','speed':115,'damage':max(1,int(round(34*enemy_damage_scale))),
                'cool':.85,'shot_cd':1.55,'special_cd':.9,'dir':-1,'flash':0,'dash_tag':-1,'boss_id':14,'region_id':14,'final_boss':True,'bestiary_id':'boss_level_150_B','boss_variant':1502,'phase2':False,'final_phase':1,'final_attack_index':0,'final_wing_hp':260,'final_wing_max':260,'float_phase':0.0,'storm_left':0,'storm_timer':0.0})
            regional_hp=max(120,int(round((145+14*24+150*1.35)*enemy_hp_scale)))
            self.enemies.append({'x':1120.,'y':72.,'vx':0.,'vy':0.,'grounded':True,
                'jump_cd':.8,'hp':regional_hp,'max':regional_hp,'kind':'boss','speed':124,'damage':max(1,int(round(47*enemy_damage_scale))),
                'cool':1.0,'shot_cd':2.0,'special_cd':3.2,'dir':1,'flash':0,'dash_tag':-1,
                'boss_id':14,'region_id':14,'final_boss':False,'bestiary_id':'boss_level_150_A','boss_variant':1501,'phase2':False,'storm_left':0,'storm_timer':0.0})
            self.merchant_return_t=3.4; self.merchant_returned=False
            self.boss_intro={'phase':'to_boss','elapsed':0.0,'start':self.camera,'target':max(0.0,1450-self.width/(2*max(1,self.scale)))}
            self.exit_x=self.world_w+500
            self.say('LEVEL 150 — THE LAST CHAMBER: THE FORTRESS REGENT AWAKENS!')
            for spawned_enemy in self.enemies:self.record_bestiary_encounter(spawned_enemy)
            self.save_progress()
            return
        self.final_shop_battle=False
        self.world_w=2500+min(900,self.level*18)
        # Every ten levels the entire region changes.
        self.platforms=[(0,0,self.world_w,72)]
        layout_rng=random.Random(0xA5F411 + self.level*7919 + stage*104729)
        # Platform count scales with world length, keeping the route populated
        # even in late-game chambers. Each level gets its own seeded layout.
        platform_count=max(7,min(12,int(self.world_w//360)))
        platform_step=(self.world_w-560)/max(1,platform_count-1)
        for pi in range(platform_count):
            base_x=280 + pi*platform_step
            px=base_x + layout_rng.randint(-38,38)
            py=layout_rng.randint(132,292)
            pw=layout_rng.randint(158,218)
            self.platforms.append((px,py,pw,layout_rng.randint(20,29)))
        # Plains (region 0) are the safe starter biome: no environmental hazards.\n        # Region-specific hazards are added to the ground; platform routes stay intact.
        self.hazards=[]
        hazard_kinds={1:'mud',3:'thorns',5:'rocks',6:'ice',7:'fire',
                      8:'water',9:'poison',11:'crystal',12:'grave',13:'rift'}
        feature_kind=hazard_kinds.get(stage)
        if feature_kind:
            for hi in range(5 if feature_kind in ('mud','water','ice') else 4):
                hx=random.uniform(300,self.world_w-260)
                hw=random.uniform(105,185) if feature_kind in ('mud','water','ice') else random.uniform(58,100)
                self.hazards.append({'x':hx,'w':hw,'kind':feature_kind,
                                     'cooldown':random.uniform(.2,1.4),'phase':random.random()*6.28})
        self.region_feature=self.REGION_FEATURES.get(stage,'')
        self.environment_hit_cd=0.0
        self.px=110; self.py=72; self.vx=self.vy=0; self.camera=0
        self.enemies=[]; self.pickups=[]; self.crates=[]; self.projectiles=[]; self.enemy_projectiles=[]; self.boss_warnings=[]; self.boss_strikes=[]
        self.portal_activated=False; self.clear_crates_spawned=False
        count=min(16,max(3,int(round((3 if stage==0 else 5)+min(11,self.level//2)+stage)*enemy_count_scale)))
        roster=self.LEVEL_ENEMY_ROSTERS[max(0,min(149,self.level-1))]
        for i in range(count):
            ex=random.uniform(420,self.world_w-260)
            # Guarantee every level's three signature creatures are represented.
            species=roster[i] if i < len(roster) else random.choice(roster)
            kind,base_hp,base_speed,base_damage,_species_color=self.REGION_ENEMY_DATA[species]
            ey=72
            if kind=='bowtorn':
                firing_platforms=[p for p in self.platforms[1:] if p[2]>=150]
                if firing_platforms:
                    plat=random.choice(firing_platforms)
                    ex=random.uniform(plat[0]+28,plat[0]+plat[2]-28)
                    ey=plat[1]+plat[3]
            hp=max(1,int(round((base_hp+self.level//5)*enemy_hp_scale)))
            speed=base_speed
            damage=max(1,int(round((base_damage+stage*2)*enemy_damage_scale)))
            self.enemies.append({'x':ex,'y':ey,'vx':0.0,'vy':0.0,'grounded':True,
                                 'jump_cd':random.uniform(.2,1.0),'hp':hp,'max':hp,
                                 'kind':kind,'species':species,'speed':speed,'damage':damage,
                                 'agility':clamp(speed/150.0,.25,1.35),
                                 'detect_range':420 if kind in ('bowtorn','skyrend') else (300 if kind in ('shiver','nightmare') else 245),
                                 'attack_style':{'drifter':'melee_lunge','shiver':'rapid_pounce','bowtorn':'ranged_volley','deep_drifter':'heavy_slam','nightmare':'ambush_burst','skyrend':'airborne_shot'}.get(kind,'melee_lunge'),
                                 'cooldown_base':{'drifter':1.45,'shiver':.82,'bowtorn':1.7,'deep_drifter':2.2,'nightmare':1.15,'skyrend':1.55}.get(kind,1.5),
                                 'visual_seed':sum((j+1)*ord(ch) for j,ch in enumerate(species)),
                                 'float_phase':random.random()*6.28,
                                 'cool':random.random()*1.5,'shot_cd':1.0+random.random()*1.5,
                                 'special_cd':2.0+random.random()*2.0,
                                 'dir':random.choice([-1,1]),'flash':0,'dash_tag':-1})
        # No global rare pool: every ordinary spawn belongs to this exact level.
        # Bosses are level milestones, not crate lottery outcomes:
        # x5 -> one regional boss; x10 -> two regional bosses.
        boss_count = 2 if self.level % 10 == 0 else (1 if self.level % 5 == 0 else 0)
        if boss_count and getattr(self, 'boss_defeated_level', 0) != self.level:
            # Milestone encounters are REGIONAL MINI-BOSSES, never the final boss.
            # Keep their level/region identity while using the proven mini_boss
            # archetype so the regional palette and 66x78 combat model are used.
            mini_hp=max(1, int(round((38 + stage*15 + self.level)*enemy_hp_scale)))
            mini_speed=58 + stage*9
            mini_damage=max(1, int(round((16 + stage*3)*enemy_damage_scale)))
            boss_positions = [self.world_w-470, self.world_w-285] if boss_count == 2 else [self.world_w-390]
            for boss_index, boss_x in enumerate(boss_positions):
                boss_key='boss_level_%03d_%s'%(self.level,'AB'[boss_index] if boss_count==2 else 'A')
                if boss_key in getattr(self,'boss_defeated_ids',set()):
                    continue
                self.enemies.append({'x':boss_x,'y':72.,'vx':0.,'vy':0.,'grounded':True,
                    'jump_cd':.8,'hp':mini_hp,'max':mini_hp,'kind':'mini_boss',
                    'speed':mini_speed,'damage':mini_damage,
                    'cool':1.0,'shot_cd':2.4,'special_cd':3.2,
                    'dir':-1 if boss_index == 0 else 1,'flash':0,'dash_tag':-1,
                    'boss_id':stage % 5,'region_id':stage,'regional_boss':True,
                    'bestiary_id':boss_key,
                    'boss_variant':self.level*10+boss_index,'boss_pair_count':boss_count,'phase2':False,'storm_left':0,'storm_timer':0.0})
            if self.enemies and any(enemy.get('regional_boss') for enemy in self.enemies):
                self.say(('TWO REGIONAL BOSSES APPROACH!' if boss_count == 2 else
                          'WARNING — '+self.REGION_BOSSES[stage]+' APPROACHES!'))
                self.boss_intro={'phase':'to_boss','elapsed':0.0,'start':self.camera,
                    'target':max(0.0,boss_positions[-1]-self.width/(2*max(1,self.scale)))}
            elif boss_count:
                self.boss_defeated_level=self.level
        # Register every creature present on this level immediately; the book stores one row per species and an encounter counter.
        for spawned_enemy in self.enemies:
            self.record_bestiary_encounter(spawned_enemy)
        # All meaningful supplies are inside breakable caches, never dropped by enemies.
        for ci in range(min(10,4+stage)):
            cx=random.uniform(300,self.world_w-180)
            self.crates.append({'x':cx,'y':72.0,'hp':5,'max':5,'opened':False,'reward':random.choice(['ammo','med','scrap','relic']),'region':int(getattr(self,'stage',0))})
        self.exit_x=self.world_w*0.5
        if self.level % 5 == 0:
            self.say('LEVEL %02d — %s | REGIONAL BOSS!'%(self.level,self.stage_name()))
        else:
            self.say('LEVEL %02d — %s'%(self.level,self.stage_name()))
        self.save_progress()
    def save_progress(self):
        if not self.save_enabled or not self.save_path:return
        data={'save_format_version':SAVE_FORMAT_VERSION,'game_version':'ASHFALL-150','campaign_levels':150,'region_count':15,'levels_per_region':10,'level':int(self.level),'health':int(self.health),'medkits':int(self.medkits),'ammo':int(self.ammo),
              'scrap':int(self.scrap),'weapon':self.weapon,'sword_damage':int(self.sword_damage),
              'bow_damage':int(self.bow_damage),'bow_speed':float(self.bow_speed),'max_health':int(self.max_health),'armor_level':int(self.armor_level),'dash_damage':int(self.dash_damage),'supercharge_unlocked':bool(self.supercharge_unlocked),'auto_attack_unlocked':bool(getattr(self,'auto_attack_unlocked',False)),'auto_attack_enabled':bool(getattr(self,'auto_attack_enabled',False)),'in_shop':bool(self.in_shop),
              'difficulty':self.difficulty,'hardcore':bool(self.hardcore),'bestiary_seen':sorted(self.bestiary_seen),'bestiary_counts':{str(k):max(0,int(v)) for k,v in getattr(self,'bestiary_counts',{}).items()},'companion_tokens':int(getattr(self,'companion_tokens',len(getattr(self,'companions',[])))),'companions':[{'x':float(a.get('x',self.px)),'y':float(a.get('y',self.py)),'cool':float(a.get('cool',1.0)),'kind':a.get('kind','swordsman') if a.get('kind') in ('swordsman','archer') else 'swordsman','hp':int(a.get('hp',48)),'max_hp':int(a.get('max_hp',48)),'vy':float(a.get('vy',0.0)),'grounded':bool(a.get('grounded',True)),'jump_count':int(a.get('jump_count',0)),'heal_cd':float(a.get('heal_cd',0.0))} for a in getattr(self,'companions',[])[:8]],'companion_level':int(getattr(self,'companion_level',1)), 'boss_defeated_level':int(getattr(self,'boss_defeated_level',0)), 'boss_defeated_ids':sorted(getattr(self,'boss_defeated_ids',set()))}
        try:
            os.makedirs(os.path.dirname(self.save_path) or '.',exist_ok=True)
            tmp=self.save_path+'.tmp'
            with open(tmp,'w',encoding='utf-8') as f: json.dump(data,f)
            os.replace(tmp,self.save_path)
        except Exception as exc:
            self.say('SAVE FAILED')
    def load_progress(self):
        if not self.save_path:return False
        try:
            with open(self.save_path,'r',encoding='utf-8') as f:data=json.load(f)
            self.level=max(1,min(150,int(data.get('level',1))))
            self.difficulty=data.get('difficulty','normal') if data.get('difficulty') in ('easy','normal','hard','impossible') else 'normal'
            self.hardcore=bool(data.get('hardcore',False))
            self.boss_defeated_level=max(0,min(150,int(data.get('boss_defeated_level',0))))
            self.boss_defeated_ids=set(str(x) for x in data.get('boss_defeated_ids',[]) if isinstance(x,str))
            self.bestiary_seen=set(data.get('bestiary_seen',[]))
            raw_counts=data.get('bestiary_counts',{})
            self.bestiary_counts={str(k):max(0,int(v)) for k,v in raw_counts.items()} if isinstance(raw_counts,dict) else {}
            self.companion_level=max(1,min(5,int(data.get('companion_level',1))))
            # Companions belong to this save slot only; restore this slot's own party.
            raw_companions=data.get('companions',[])
            self.companions=[]
            if isinstance(raw_companions,list):
                for a in raw_companions[:8]:
                    if not isinstance(a,dict): continue
                    kind=a.get('kind','swordsman')
                    if kind not in ('swordsman','archer'): kind='swordsman'
                    self.companions.append({'x':float(a.get('x',self.px)),'y':float(a.get('y',self.py)),
                        'cool':max(0.0,float(a.get('cool',1.0))),'kind':kind,
                        'hp':max(0,int(a.get('hp',48))),'max_hp':max(1,int(a.get('max_hp',48))),
                        'vy':float(a.get('vy',0.0)),'grounded':bool(a.get('grounded',True)),
                        'jump_count':max(0,int(a.get('jump_count',0))),'heal_cd':max(0.0,float(a.get('heal_cd',0.0)))})
            self.companion_tokens=max(len(self.companions),min(8,int(data.get('companion_tokens',len(self.companions)))))
            self.max_health=max(100,min(200,int(data.get('max_health',100))))
            self.health=max(1,min(self.max_health,int(data.get('health',100))))
            self.armor_level=max(0,min(5,int(data.get('armor_level',0))))
            self.dash_damage=max(3,min(12,int(data.get('dash_damage',3))))
            self.supercharge_unlocked=bool(data.get('supercharge_unlocked',False))
            self.auto_attack_unlocked=bool(data.get('auto_attack_unlocked',False))
            self.auto_attack_enabled=bool(data.get('auto_attack_enabled',False))
            self.medkits=max(0,int(data.get('medkits',2))); self.ammo=max(0,int(data.get('ammo',40)))
            self.scrap=max(0,min(300,int(data.get('scrap',0))))
            self.weapon=data.get('weapon','sword') if data.get('weapon') in ('sword','bow') else 'sword'
            self.sword_damage=max(2,min(6,int(data.get('sword_damage',2))))
            self.bow_damage=max(2,min(5,int(data.get('bow_damage',2)))); self.bow_speed=max(820,min(900,float(data.get('bow_speed',820))))
            was_shop=bool(data.get('in_shop',False))
            self.make_level()
            if was_shop and self.level<150:self.enter_shop()
            return True
        except FileNotFoundError:return False
        except Exception:
            self.say('SAVE COULD NOT BE LOADED'); return False
    def reset_run(self):
        self.level=1; self.boss_defeated_level=0; self.boss_defeated_ids=set(); self.bestiary_seen=set(); self.bestiary_counts={}; self.companions=[]; self.companion_tokens=0; self.companion_level=1; self.max_health=100; self.health=100; self.armor_level=0; self.dash_damage=3; self.supercharge_unlocked=False; self.auto_attack_unlocked=False; self.auto_attack_enabled=False; self.bow_charge_t=0.0; self.bow_charge_fired=False; self.medkits=2; self.ammo=40; self.scrap=0; self.kills=0
        self.weapon='sword'; self.sword_damage=2; self.bow_damage=2; self.bow_speed=820
        self.dead=False; self.won=False; self.in_shop=False; self.final_shop_battle=False
        self.merchant_returned=False; self.merchant_return_t=0; self.med_use_t=0
        self.fire_held=False; self.hit_held=False; self.bow_charge_t=0.0; self.bow_charge_fired=False; self.make_level(); self.save_progress()
    def start_sandbox(self):
        self.sandbox_mode=True; self.sandbox_invincible=False; self.save_enabled=False
        self.paused=False; self.dead=False; self.won=False; self.in_shop=False
        self.level=1; self.max_health=100; self.health=100; self.armor_level=0; self.sandbox_region=0
        self.dash_damage=3; self.supercharge_unlocked=False; self.medkits=2; self.ammo=40
        self.scrap=0; self.sword_damage=2; self.bow_damage=2; self.bow_speed=820
        self.weapon='sword'; self.make_level(); self.enemies=[]; self.pickups=[]
        self.exit_x=self.world_w+10000; self.say('SANDBOX — EXPERIMENT FREELY')

    def spawn_sandbox_enemy(self, kind):
        if not self.sandbox_mode:return
        stats={'drifter':(3,62,12),'shiver':(3,132,14),'bowtorn':(4,48,15),
               'deep_drifter':(7,42,21),'nightmare':(6,82,18),'skyrend':(5,88,16),
               'mini_boss':(65,65,20),'boss':(220,105,25),'hollow_stalker':(9,78,24),'ember_widow':(8,58,22),'pale_oracle':(7,52,18),'rift_beast':(12,46,28),'crownless':(15,64,30)}
        hp,speed,damage=stats.get(kind,stats['drifter'])
        x=clamp(self.px+random.choice([-1,1])*random.randint(220,380),80,self.world_w-80)
        enemy={'x':float(x),'y':72.0,'vx':0.0,'vy':0.0,'grounded':True,
               'jump_cd':.8,'hp':hp,'max':hp,'kind':kind,'speed':speed,
               'damage':damage,'cool':.5,'shot_cd':1.4,'special_cd':2.0,
               'dir':1 if self.px>x else -1,'flash':0,'dash_tag':-1,
               'boss_id':self.stage,'phase2':False,'storm_left':0,'storm_timer':0.0}
        self.enemies.append(enemy); self.say(kind.upper().replace('_',' ')+' SPAWNED')

    def sandbox_spawn_species(self, species):
        if not self.sandbox_mode:return
        data=self.REGION_ENEMY_DATA.get(species)
        if not data:
            self.spawn_sandbox_enemy(species); return
        archetype,hp,speed,damage,palette=data
        x=clamp(self.px+random.choice([-1,1])*random.randint(220,380),80,self.world_w-80)
        enemy={'x':float(x),'y':72.0,'vx':0.0,'vy':0.0,'grounded':True,
               'jump_cd':.8,'hp':max(1,int(hp)),'max':max(1,int(hp)),
               'kind':archetype,'species':species,'bestiary_id':species,
               'speed':speed,'damage':damage,'cool':.5,'shot_cd':1.4,
               'special_cd':2.0,'dir':1 if self.px>x else -1,'flash':0,
               'dash_tag':-1,'boss_id':self.stage,'phase2':False,
               'storm_left':0,'storm_timer':0.0}
        self.enemies.append(enemy); self.say(species.replace('_',' ').upper()+' SPAWNED')

    def sandbox_give_companion(self, kind='swordsman'):
        if not self.sandbox_mode:return
        if len(self.companions)>=8:
            self.say('COMPANION LIMIT: 8'); return
        kind='archer' if kind=='archer' else 'swordsman'
        self.companions.append({'x':self.px-55-len(self.companions)*18,'y':self.py+25,
            'cool':.5,'kind':kind,'hp':48,'max_hp':48,'vy':0.0,
            'grounded':True,'jump_count':0,'heal_cd':0.0})
        self.companion_tokens=len(self.companions); self.say(kind.upper()+' COMPANION ADDED')

    def sandbox_spawn_crates(self, count=1):
        if not self.sandbox_mode:return
        rewards=['ammo','med','scrap','relic','companion','companion_archer']
        for i in range(max(1,min(20,int(count)))):
            x=clamp(self.px+260+i*105,100,self.world_w-100)
            self.crates.append({'x':float(x),'y':72.0,'hp':5,'max':5,
                'opened':False,'reward':random.choice(rewards),'region':int(getattr(self,'stage',0))})
        self.say('%d CRATE(S) SPAWNED'%max(1,min(20,int(count))))

    def mimic_combat_stats(self, level=None, region=None):
        # Chest mimics use the active campaign level/region. Sandbox can pass
        # an explicitly selected region without changing the current arena.
        use_level=self.level if level is None else max(1,min(150,int(level)))
        use_region=self.stage if region is None else max(0,min(14,int(region)))
        scale={'easy':.82,'normal':1.0,'hard':1.35,'impossible':1.75}.get(self.difficulty,1.0)
        hp=max(1,int(round((22+use_level*.12)*scale)))
        damage=max(1,int(round((12+use_region*.45)*scale)))
        speed=120+use_region*2.5
        return hp,speed,damage

    def sandbox_spawn_mimic(self, region=None):
        if not self.sandbox_mode:return
        region=max(0,min(14,int(getattr(self.parent,'sandbox_region',self.stage) if region is None else region)))
        mimic_level=region*10+1
        x=clamp(self.px+random.choice([-1,1])*random.randint(220,340),80,self.world_w-80)
        hp,speed,damage=self.mimic_combat_stats(mimic_level,region)
        self.enemies.append({'x':float(x),'y':72.0,'vx':0.0,'vy':0.0,'grounded':True,
            'jump_cd':.15,'hp':hp,'max':hp,'kind':'mimic','speed':speed,
            'damage':damage,'cool':.5,'shot_cd':0.0,'special_cd':.4,
            'dir':-1 if x>self.px else 1,'flash':0.0,'dash_tag':-1,
            'mimic_jaw':0.0,'rare':True,'region':region,'sandbox_region':region})
        self.say('REGIONAL MIMIC — '+self.REGION_NAMES[region]+' SPAWNED')

    def sandbox_spawn_regional_boss(self, region):
        if not self.sandbox_mode:return
        region=max(0,min(14,int(region)))
        scale={'easy':(.82,.82),'normal':(1.0,1.0),'hard':(1.45,1.35),'impossible':(2.0,1.8)}.get(self.difficulty,(1.0,1.0))
        hp_scale,damage_scale=scale
        boss_level=region*10+5
        hp=max(120,int(round((145+region*24+boss_level*1.35)*hp_scale)))
        speed=82+region*3
        damage=max(1,int(round((19+region*2)*damage_scale)))
        x=clamp(self.px+random.choice([-1,1])*random.randint(260,390),100,self.world_w-120)
        boss_key='boss_region_%02d'%region
        self.enemies.append({'x':float(x),'y':72.0,'vx':0.0,'vy':0.0,'grounded':True,
            # Sandbox regional champions use the established mini_boss combat and
            # render archetype. regional_boss keeps their boss-specific identity,
            # phase-two attacks, bestiary tracking and defeat handling intact.
            'jump_cd':.8,'hp':hp,'max':hp,'kind':'mini_boss','speed':speed,'damage':damage,
            'cool':1.0,'shot_cd':2.0,'special_cd':3.2,'dir':-1 if x>self.px else 1,
            'flash':0,'dash_tag':-1,'boss_id':region,'region_id':region,
            'regional_boss':True,'final_boss':False,'bestiary_id':boss_key,
            'boss_variant':region*101+501,'phase2':False,'storm_left':0,'storm_timer':0.0})
        self.record_bestiary_encounter(self.enemies[-1])
        self.say(self.REGION_BOSSES[region]+' — SANDBOX BOSS SUMMONED')

    def _final_boss_unleash(self, e):
        """Cycle all 15 regional signatures plus five Regent-only attack combos."""
        phase=int(e.get('final_phase',2))
        if phase>=3:
            idx=15+(int(e.get('final_attack_index',15))-15)%5
            e['final_attack_index']=15+(idx-14)%5
        else:
            idx=int(e.get('final_attack_index',0))%20
            e['final_attack_index']=(idx+1)%20
        px=clamp(self.px,45,self.world_w-45)
        def mark(x, kind, timer=1.0, radius=58, damage=22):
            self.boss_warnings.append({'x':clamp(x,40,self.world_w-40),'timer':timer,
                'kind':kind,'radius':radius,'damage':damage})
        def line(kind, offsets, radius=54, damage=20, timer=1.0):
            for off in offsets: mark(px+off,kind,timer+abs(off)*.0005,radius,damage)

        # First fifteen patterns deliberately mirror the regional champions.
        regional=idx
        if regional==0:                         # Stormcaller / region 1
            mark(px,'lightning',.85,56,28)
            e['storm_left']=3; e['storm_timer']=.38
        elif regional==1:                       # Earthshaker / region 2
            line('quake',(-130,0,130),62,24,1.0)
        elif regional==2:                       # Ball lightning / region 3
            mark(e['x'],'ball',.65,42,0); mark(e['x'],'homing',.85,48,0)
        elif regional==3:                       # Rift wave / region 4
            line('rift',(-220,-110,0,110,220),50,21,.9)
        elif regional==4:                       # Soul chains / region 5
            line('soul',(-90,0,90),64,25,1.0)
        elif regional==5:                       # Stone barrage / region 6
            line('quake',(-180,-90,0,90,180),55,21,.9)
        elif regional==6:                       # Ice shard storm / region 7
            line('ice',(-120,0,120),58,23,.85)
        elif regional==7:                       # Cinder eruption / region 8
            line('lightning',(-100,0,100),52,25,.9)
        elif regional==8:                       # Drowned surge / region 9
            mark(e['x'],'ball',.62,46,0); line('ice',(-75,75),48,18,1.0)
        elif regional==9:                       # Plague cloud / region 10
            line('soul',(-150,0,150),60,20,1.05)
        elif regional==10:                      # Ashen wave / region 11
            line('rift',(-190,-95,0,95,190),52,22,.95)
        elif regional==11:                      # Crystal barrage / region 12
            mark(e['x'],'ball',.6,50,0); mark(px,'quake',1.0,68,24)
        elif regional==12:                      # Grave hands / region 13
            line('soul',(-120,-40,40,120),58,23,1.0)
        elif regional==13:                      # Rift hunter / region 14
            line('rift',(-240,-120,0,120,240),54,23,.85)
        elif regional==14:                      # Fortress volley / region 15
            line('quake',(-150,0,150),66,25,.95)
            mark(e['x'],'homing',.78,48,0)
        # Five attacks unique to the Fortress Regent. Each combines multiple
        # attack lanes/projectile types so the player must read the whole arena.
        elif idx==15:                            # 1. Crownfall Cataclysm
            mark(px,'lightning',.72,62,32)
            line('quake',(-170,0,170),68,27,.95)
            line('rift',(-220,-110,110,220),48,23,1.12)
        elif idx==16:                            # 2. Black Sun Barrage
            for off in (-85,0,85): mark(e['x']+off,'ball',.62,48,0)
            for off in (-145,145): mark(e['x']+off,'homing',.86,52,0)
            line('soul',(-95,95),58,24,1.15)
        elif idx==17:                            # 3. Iron Rain
            line('quake',(-240,-160,-80,0,80,160,240),62,26,.88)
            line('lightning',(-115,115),50,29,1.08)
        elif idx==18:                            # 4. Rift Prison
            line('rift',(-260,-195,-130,-65,0,65,130,195,260),43,24,.82)
            mark(px,'homing',.95,56,0)
            mark(e['x'],'ball',.72,46,0)
        else:                                   # 5. King's Judgement
            line('soul',(-180,-90,0,90,180),66,28,.9)
            mark(px,'lightning',1.15,58,32)
            mark(e['x'],'homing',.78,54,0)
        e['special_cd']=(5.8 if phase==1 else (3.4 if phase==2 else 1.75))

    def _final_boss_player_hit(self, e, damage, hit_x, hit_y):
        # The Regent's whole body remains vulnerable in every phase. In phase two
        # the wings are visual only, so melee, dash and arrows all deal normal damage.
        if not e.get('final_boss'):
            e['hp']-=damage; e['flash']=.15
            return 'body'
        e['hp']-=damage
        e['flash']=.15
        return 'body'

    def sandbox_spawn_final_boss(self):
        if not self.sandbox_mode:return
        hp_scale,damage_scale={'easy':(.82,.82),'normal':(1.0,1.0),'hard':(1.45,1.35),'impossible':(2.0,1.8)}.get(self.difficulty,(1.0,1.0))
        hp=max(1,int(round(1000*hp_scale)))
        x=clamp(self.px+random.choice([-1,1])*random.randint(300,420),100,self.world_w-120)
        self.enemies.append({'x':float(x),'y':72.0,'vx':0.0,'vy':0.0,'grounded':True,
            'jump_cd':1.0,'hp':hp,'max':hp,'kind':'boss','speed':115,
            'damage':max(1,int(round(34*damage_scale))),'cool':.85,'shot_cd':1.55,
            'special_cd':.9,'dir':-1 if x>self.px else 1,'flash':0,'dash_tag':-1,
            'boss_id':14,'region_id':14,'final_boss':True,
            'bestiary_id':'boss_level_150_B','boss_variant':1502,
            'phase2':False,'final_phase':1,'final_attack_index':0,'final_wing_hp':260,'final_wing_max':260,'float_phase':0.0,'storm_left':0,'storm_timer':0.0})
        self.record_bestiary_encounter(self.enemies[-1])
        self.say('THE FORTRESS REGENT — FINAL BOSS SUMMONED')

    def sandbox_set_environment(self, region):
        if not self.sandbox_mode:return
        self.level=max(1,min(150,int(region)*10+1))
        if hasattr(self,'parent') and self.parent is not None and hasattr(self.parent,'sandbox_region'): self.parent.sandbox_region=int(region)
        self.make_level(); self.enemies=[]; self.pickups=[]
        self.boss_intro=None; self.exit_x=self.world_w+10000
        self.say('ENVIRONMENT: '+self.REGION_NAMES[int(region)])

    def sandbox_give_upgrades(self):
        if not self.sandbox_mode:return
        self.max_health=200; self.health=200; self.armor_level=5; self.dash_damage=12
        self.sword_damage=12; self.bow_damage=12; self.bow_speed=1100
        self.supercharge_unlocked=True; self.medkits=99; self.ammo=999; self.scrap=300
        self.say('ALL UPGRADES GRANTED')

    def sandbox_clear_enemies(self):
        if self.sandbox_mode:
            self.enemies.clear(); self.enemy_projectiles.clear(); self.boss_warnings.clear(); self.boss_strikes.clear()
            self.say('SANDBOX ARENA CLEARED')

    def ground_below(self,x,y):
        best=None
        for px,py,pw,ph in self.platforms:
            if x+18>px and x-18<px+pw and py<=y+8 and (best is None or py>best): best=py
        return best
    def damage_player(self,amount):
        if self.sandbox_mode and self.sandbox_invincible:return
        if self.invuln>0 or self.dead:return
        reduction=min(.40,self.armor_level*.08)
        actual=max(1,int(round(amount*(1.0-reduction))))
        self.health=max(0,self.health-actual); self.invuln=.8
        root=self.parent; audio=getattr(root,'audio',None)
        if audio:audio.sfx('hurt')
        if self.health<=0:self.dead=True; self.say('YOU DIED — TAP RESTART')
    def select_weapon(self, weapon):
        self.weapon=weapon
        self.say('IRON SWORD EQUIPPED' if weapon=='sword' else 'HUNTING BOW EQUIPPED')
    def melee(self):
        if self.dead:return
        if self.weapon=='bow':
            self.shoot(); return
        if self.attack_cd>0:return
        ax,ay=self.aim; d=length(ax,ay)
        if d<.18: ax,ay=self.facing,0
        else: ax,ay=ax/d,ay/d
        self.attack_cd=.42; self.swing_t=.22
        root=self.parent; audio=getattr(root,'audio',None)
        if audio:audio.sfx('sword')
        hit=False
        for e in self.enemies:
            dx,dy=e['x']-self.px,e['y']-(self.py+35); dd=length(dx,dy)
            projection=dx*ax+dy*ay; side=abs(dx*ay-dy*ax)
            if dd<118 and projection>-8 and side<62:
                self._final_boss_player_hit(e,self.sword_damage,e['x'],e['y']+35)
                hit=True
                if e['hp']<=0:self.kill_enemy(e)
        for crate in self.crates[:]:
            dx,dy=crate['x']-self.px,crate['y']-(self.py+25)
            if length(dx,dy)<125 and dx*ax+dy*ay>-8 and abs(dx*ay-dy*ax)<66:
                crate['hp']-=self.sword_damage; hit=True
                if crate['hp']<=0:self.break_crate(crate)
        if (not self.enemies and not self.in_shop and not self.sandbox_mode and not self.portal_activated):
            pdx=self.exit_x-self.px; pdy=150-(self.py+35); pd=length(pdx,pdy)
            if pd<175 and pdx*ax+pdy*ay>-12 and abs(pdx*ay-pdy*ax)<105:
                self.portal_activated=True; hit=True
                self.say('PORTAL ACTIVATED — WALK INTO IT!')
        if not (self.portal_activated and not self.enemies):
            pass  # No routine HIT/SWING popups over the gameplay HUD.
    def auto_attack_step(self):
        """Aim at and attack the nearest suitable enemy while auto-attack is enabled."""
        if (not getattr(self,'auto_attack_unlocked',False) or
                not getattr(self,'auto_attack_enabled',False) or
                self.in_shop or self.dead or self.paused or not self.enemies):
            return
        # Manual firing/attacking always takes priority over automation.
        if (self.weapon=='bow' and self.fire_held) or (self.weapon=='sword' and self.hit_held):
            return
        candidates=[]
        origin_y=self.py+35
        for enemy in self.enemies:
            dx=enemy['x']-self.px; dy=enemy['y']-origin_y
            distance=length(dx,dy)
            if self.weapon=='sword':
                if distance>116 or abs(dy)>100: continue
            else:
                if distance>900 or abs(dy)>420: continue
            candidates.append((distance,dx,dy))
        if not candidates:return
        distance,dx,dy=min(candidates,key=lambda item:item[0])
        if distance<1:return
        if self.weapon=='sword':
            if self.attack_cd>0:return
        else:
            if self.fire_cd>0 or self.ammo<=0:return
        old_aim=self.aim
        self.aim=[dx/distance,dy/distance]
        try:
            if self.weapon=='sword': self.melee()
            else: self.shoot()
        finally:
            self.aim=old_aim

    def spawn_pickup(self,x,y,kind,amount=1):
        # Physical drops bounce once, settle on the floor, and remain until collected.
        self.pickups.append({'x':float(x),'y':float(y),'kind':kind,'amount':int(amount),
                             'vx':random.uniform(-65,65),'vy':random.uniform(115,190),'life':55.0})

    def spawn_clear_crates(self):
        """Drop 1-5 bonus caches from the sky after the chamber is cleared."""
        count=random.randint(1,5)
        surfaces=list(self.platforms) if self.platforms else [(0,0,self.world_w,72)]
        for _ in range(count):
            sx,sy,sw,sh=random.choice(surfaces)
            x=random.uniform(sx+28,max(sx+29,sx+sw-28))
            landing_top=sy+sh
            self.crates.append({'x':float(x),'y':float(landing_top+random.uniform(360,520)),
                'hp':5,'max':5,'opened':False,
                'reward':random.choice(['ammo','med','scrap','relic']),'region':int(getattr(self,'stage',0)),
                'vy':random.uniform(-25,20),'falling':True,'fall_target':landing_top})
        self.say('THE SKY DROPS %d SUPPLY CACHE%s!'%(count,'' if count==1 else 'S'))

    def collect_pickup(self,item):
        kind=item.get('kind','scrap'); amount=max(1,int(item.get('amount',1)))
        if kind=='ammo': self.ammo=min(999,self.ammo+amount); self.say('ARROWS +%d'%amount)
        elif kind=='med': self.medkits=min(99,self.medkits+amount); self.say('BANDAGE +%d'%amount)
        elif kind=='relic': self.add_scrap(amount); self.say('RELIC +%d SCRAP'%amount)
        elif kind in ('companion','companion_swordsman','companion_archer'):
            self.companion_tokens+=1
            recruit_kind = 'archer' if kind == 'companion_archer' else ('archer' if kind=='companion' and self.companion_tokens%2 else 'swordsman')
            self.companions.append({'x':self.px,'y':self.py+35,'cool':1.0,'kind':recruit_kind,'hp':48,'max_hp':48,'vy':0.0,'grounded':True,'jump_count':0})
            self.say(('ARCHER' if recruit_kind=='archer' else 'SWORDSMAN')+' COMPANION RECRUITED!')
        else: self.add_scrap(amount); self.say('SCRAP +%d'%amount)
        self.save_progress()

    def spawn_crate_enemy(self, x, kind, boss_count=1):
        """Spawn a crate ambush using only enemies from unlocked/current regions."""
        x=clamp(float(x),120,self.world_w-140)
        stage=max(0,min(14,int(getattr(self,'stage',0))))
        diff={'easy':(.82,.82,.82),'normal':(1.0,1.0,1.0),
              'hard':(1.35,1.45,1.35),'impossible':(1.75,2.0,1.8)}.get(self.difficulty,(1.0,1.0,1.0))
        _, hp_scale, damage_scale=diff
        if kind=='final_boss':
            if self.level < 150 or not self.final_shop_battle:
                logging.warning('Ignored crate final-boss request outside the final arena (level %s)', self.level)
                return
            hp=max(1,int(round(220*hp_scale)))
            self.enemies.append({'x':x,'y':72.,'vx':0.,'vy':0.,'grounded':True,
                'jump_cd':1.0,'hp':hp,'max':hp,'kind':'boss','speed':105,
                'damage':max(1,int(round(25*damage_scale))), 'cool':1.0,
                'shot_cd':1.8,'special_cd':3.0,'dir':-1,'flash':0,'dash_tag':-1,
                'boss_id':stage,'region_id':stage,'final_boss':False,'phase2':False,'storm_left':0,'storm_timer':0.0})
            self.say('THE FINAL BOSS EMERGES FROM THE CACHE!')
            return
        if kind in ('zone_boss','two_zone_bosses'):
            mini_hp=max(1,int(round((38+stage*15+self.level)*hp_scale)))
            offsets=[-105,105] if kind=='two_zone_bosses' else [0]
            for i,offset in enumerate(offsets):
                ex=clamp(x+offset,100,self.world_w-120)
                self.enemies.append({'x':ex,'y':72.,'vx':0.,'vy':0.,'grounded':True,
                    'jump_cd':.8,'hp':mini_hp,'max':mini_hp,'kind':'mini_boss',
                    'speed':58+stage*9,'damage':max(1,int(round((16+stage*3)*damage_scale)),),'cool':1.0,
                    'shot_cd':2.4,'special_cd':3.2,'dir':-1 if i==0 else 1,'flash':0,
                    'dash_tag':-1,'boss_id':stage % 5,'region_id':stage,'phase2':False,'storm_left':0,'storm_timer':0.0})
            self.say('TWO REGIONAL BOSSES EMERGE!' if len(offsets)==2 else 'A REGIONAL BOSS EMERGES!')
            return
        roster=self.LEVEL_ENEMY_ROSTERS[max(0,min(149,self.level-1))]
        species=random.choice(roster)
        enemy_kind,base_hp,base_speed,base_damage,_species_color=self.REGION_ENEMY_DATA[species]
        hp=max(1,int(round((base_hp+self.level//5)*hp_scale)))
        speed=base_speed
        damage=max(1,int(round((base_damage+stage*2)*damage_scale)))
        ey=72.
        if enemy_kind=='bowtorn':
            platforms=[p for p in self.platforms[1:] if p[2]>=150]
            if platforms:
                plat=min(platforms,key=lambda p:abs((p[0]+p[2]/2)-x))
                x=clamp(x,plat[0]+28,plat[0]+plat[2]-28); ey=plat[1]+plat[3]
        self.enemies.append({'x':x,'y':ey,'vx':0.,'vy':0.,'grounded':True,
            'jump_cd':random.uniform(.2,1.0),'hp':hp,'max':hp,'kind':enemy_kind,
            'species':species,'speed':speed,'damage':damage,
            'agility':clamp(speed/150.0,.25,1.35),
            'detect_range':420 if enemy_kind in ('bowtorn','skyrend') else (300 if enemy_kind in ('shiver','nightmare') else 245),
            'attack_style':{'drifter':'melee_lunge','shiver':'rapid_pounce','bowtorn':'ranged_volley','deep_drifter':'heavy_slam','nightmare':'ambush_burst','skyrend':'airborne_shot'}.get(enemy_kind,'melee_lunge'),
            'cooldown_base':{'drifter':1.45,'shiver':.82,'bowtorn':1.7,'deep_drifter':2.2,'nightmare':1.15,'skyrend':1.55}.get(enemy_kind,1.5),
            'visual_seed':sum((j+1)*ord(ch) for j,ch in enumerate(species)),
            'float_phase':random.random()*6.28,
            'cool':random.random()*1.5,'shot_cd':1.0+random.random()*1.5,
            'special_cd':2.0+random.random()*2.0,'dir':random.choice([-1,1]),
            'flash':0,'dash_tag':-1})
        self.say('A %s WAS HIDING IN THE CACHE!'%species.upper().replace('_',' '))

    def break_crate(self, crate):
        if crate not in self.crates:return
        self.crates.remove(crate)
        # One crate in a hundred is a living Mimic. It reveals its jaws and
        # springs after the player instead of giving up its treasure freely.
        if random.random()<0.01:
            hp,speed,damage=self.mimic_combat_stats()
            self.enemies.append({'x':float(crate['x']),'y':float(crate['y']),'vx':0.0,'vy':0.0,
                'grounded':False,'jump_cd':.15,'hp':hp,'max':hp,'kind':'mimic',
                'speed':speed,'damage':damage,'cool':.5,
                'shot_cd':0.0,'special_cd':.4,'dir':-1 if crate['x']>self.px else 1,
                'flash':0.0,'dash_tag':-1,'mimic_jaw':0.0,'rare':True,'region':int(crate.get('region',getattr(self,'stage',0)))})
            self.say('!!! MIMIC! THE CRATE HAS TEETH — RUN!')
            self.save_progress()
            return
        roll=random.random()
        # Ordinary enemy ambushes remain capped at 10% per crate.
        # Crates may produce ordinary ambushes, but never bosses. Bosses are
        # spawned only by make_level() at the defined 5/10-level milestones.
        if roll < 0.10:
            self.spawn_crate_enemy(crate['x'],'random_enemy')
        elif roll < 0.20:
            reward='companion_swordsman'
            self.spawn_pickup(crate['x'],crate['y']+12,reward,1)
            self.say('CACHE OPENED — SWORDSMAN COMPANION!')
        elif roll < 0.27:
            reward='companion_archer'
            self.spawn_pickup(crate['x'],crate['y']+12,reward,1)
            self.say('CACHE OPENED — ARCHER COMPANION!')
        else:
            reward=crate.get('reward','scrap')
            amount={'ammo':16,'med':1,'relic':9,'scrap':5}.get(reward,5)
            self.spawn_pickup(crate['x'],crate['y']+12,reward,amount)
            self.say('CACHE OPENED — COLLECT YOUR REWARD!')
        self.save_progress()
        root=self.parent; audio=getattr(root,'audio',None)
        if audio:audio.sfx('crate_break')
    def shoot(self, supercharge=False):
        if (self.fire_cd>0 and not supercharge) or self.dead:return
        if self.ammo<=0:self.say('OUT OF AMMO'); self.fire_cd=.25; return
        ax,ay=self.aim; d=length(ax,ay)
        if d<.18: ax,ay=self.facing,0
        else: ax,ay=ax/d,ay/d
        self.ammo-=1; self.fire_cd=.55 if supercharge else .34
        root=self.parent; audio=getattr(root,'audio',None)
        if audio:audio.sfx('bow_shot')
        multiplier=2.2 if supercharge else 1.0
        if len(self.projectiles) < 40:
            self.projectiles.append([self.px+ax*30,self.py+38+ay*12,ax*self.bow_speed*(.88 if supercharge else 1.0),ay*self.bow_speed*(.88 if supercharge else 1.0),1.8 if supercharge else 1.5,multiplier])
        if supercharge:self.say('SUPER CHARGED SHOT! ×2.2 DAMAGE')
    def record_bestiary_encounter(self, e):
        if e.get('regional_boss'):
            key='boss_region_%02d'%int(e.get('region_id',self.region_index()))
        elif e.get('kind')=='boss':
            key=e.get('bestiary_id') or ('boss_level_%03d'%(151 if e.get('final_boss') else self.level))
        else:
            key=e.get('species') or e.get('bestiary_id') or e.get('kind','drifter')
        if not key:return
        self.bestiary_seen.add(str(key))
        self.bestiary_counts[str(key)]=int(self.bestiary_counts.get(str(key),0))+1
        # New-save initialization can happen before the slot is enabled; save again
        # after the slot is selected/started. During play, persist every encounter.
        if getattr(self,'save_enabled',False): self.save_progress()

    def kill_enemy(self,e):
        if e not in self.enemies:return
        self.enemies.remove(e); self.kills+=1
        self.combo_count=(self.combo_count+1) if self.combo_timer>0 else 1
        self.combo_timer=4.0
        self.bestiary_seen.add(e.get('species') or e.get('bestiary_id') or ('boss_level_%03d'%(151 if e.get('final_boss') else self.level) if e.get('kind')=='boss' else e.get('kind','drifter')))
        self.save_progress()
        root=self.parent; audio=getattr(root,'audio',None)
        if audio:audio.sfx('enemy_down')
        if e.get('regional_boss'):
            boss_key=e.get('bestiary_id')
            if boss_key:
                self.boss_defeated_ids.add(str(boss_key))
                self.save_progress()
            # Regional milestone mini-bosses share the mini_boss combat archetype,
            # but retain boss-level completion rules (including paired fights).
            if self.sandbox_mode:
                self.say('SANDBOX MINI-BOSS DEFEATED — SPAWN ANOTHER ANYTIME'); return
            remaining_regional=[enemy for enemy in self.enemies if enemy.get('regional_boss')]
            if remaining_regional:
                self.say('REGIONAL MINI-BOSS DEFEATED — %d REMAINING'%len(remaining_regional))
                self.save_progress()
                return
            self.boss_defeated_level=self.level
            bonus=30+self.stage*4
            self.add_scrap(bonus)
            self.say(f'{self.REGION_BOSSES[self.stage]} DEFEATED — REGION CLEARED! +{bonus} SCRAP')
            self.save_progress()
            return
        if e['kind']=='boss':
            if self.sandbox_mode:
                self.say('SANDBOX BOSS DEFEATED — SPAWN ANOTHER ANYTIME'); return
            if self.level >= 150 and e.get('final_boss'):
                self.final_boss_defeated=True
            remaining_bosses=[enemy for enemy in self.enemies if enemy.get('kind')=='boss']
            if remaining_bosses:
                if self.level >= 150 and self.final_boss_defeated:
                    self.say('THE REGENT IS DOWN — DEFEAT THE LAST GUARDIAN!')
                else:
                    self.say('BOSS DEFEATED — %d REMAINING'%len(remaining_bosses))
                self.save_progress()
                return
            self.boss_defeated_level=self.level
            if self.level >= 150:
                if self.final_boss_defeated:
                    self.won=True; self.say('THE FORTRESS REGENT HAS FALLEN — ASHFALL CLEARED'); self.save_progress()
                else:
                    self.say('THE REGIONAL GUARDIAN HAS FALLEN — THE REGENT REMAINS!')
                    self.save_progress()
            else:
                bonus=30+self.stage*4
                self.add_scrap(bonus)
                self.say(f'{self.REGION_BOSSES[self.stage]} DEFEATED — REGION CLEARED! +{bonus} SCRAP')
                self.save_progress()
            return
        if e.get('kind')=='mimic':
            bonus=45 + self.stage*8
            self.add_scrap(bonus)
            self.spawn_pickup(e['x']-18,e['y']+18,'relic',18+ self.stage*2)
            self.spawn_pickup(e['x']+22,e['y']+12,'ammo',24)
            if random.random()<.65:self.spawn_pickup(e['x'],e['y']+25,'med',2)
            self.say('MIMIC SLAIN! RARE TREASURE +%d SCRAP'%bonus)
            self.save_progress()
            return
        if e['kind']=='mini_boss':
            bonus=8 + self.stage*2
            self.add_scrap(bonus)
            self.say(f'MINI-BOSS DEFEATED — +{bonus} SCRAP')
        else:
            self.add_scrap(1 if e['kind'] in ('deep_drifter','nightmare','skyrend') else 2)
        if self.combo_count>=3 and e['kind'] not in ('boss','mini_boss'):
            bonus=min(5,self.combo_count//3)
            self.add_scrap(bonus)
            self.say(f'{self.combo_count}× KILL STREAK — BONUS +{bonus} SCRAP')
        # Defeated creatures can leave visible supplies on the ground.
        roll=random.random()
        if e['kind'] in ('boss','mini_boss'):
            self.spawn_pickup(e['x'],e['y']+18,'relic',18 if e['kind']=='boss' else 10)
            if random.random()<.75:self.spawn_pickup(e['x']+28,e['y']+10,'ammo',18)
        elif roll<.58:
            self.spawn_pickup(e['x'],e['y']+12,'scrap',2 if e.get('rare') else 1)
        elif roll<.78:
            self.spawn_pickup(e['x'],e['y']+12,'ammo',8)
        elif roll<.88:
            self.spawn_pickup(e['x'],e['y']+12,'med',1)
        elif roll<.92:
            self.spawn_pickup(e['x'],e['y']+12,'relic',5)
    def shop_price(self, item):
        return {'sword':24 + max(0,self.sword_damage-2)*18,
                'bow':30 + max(0,self.bow_damage-2)*24,
                'dash':14,'supercharge':24,'auto_attack':300,'max_hp':18,
                'armor':20,'bandage':6,'ammo':4,'companion':50,
                'companion_upgrade':35+max(0,getattr(self,'companion_level',1)-1)*25}.get(item)

    def shop_buy(self, item):
        if not self.in_shop:return
        prices={key:self.shop_price(key) for key in ('sword','bow','dash','supercharge','auto_attack','max_hp','armor','bandage','ammo','companion','companion_upgrade')}
        if item=='rest':
            self.rest_shop(); return
        if item=='companion' and len(self.companions)>=8:
            self.say('COMPANION LIMIT REACHED (8)'); return
        if item=='companion_upgrade' and getattr(self,'companion_level',1)>=5:
            self.say('COMPANION UPGRADE LIMIT REACHED'); return
        if item=='sword' and self.sword_damage>=6:
            self.say('SWORD UPGRADE LIMIT REACHED'); return
        if item=='bow' and self.bow_damage>=5:
            self.say('BOW UPGRADE LIMIT REACHED'); return
        if item=='supercharge' and self.supercharge_unlocked:
            self.say('SUPER CHARGE ALREADY UNLOCKED'); return
        if item=='auto_attack' and self.auto_attack_unlocked:
            self.say('AUTO ATTACK ALREADY UNLOCKED'); return
        if item=='max_hp' and self.max_health>=200:
            self.say('MAX HEALTH LIMIT REACHED'); return
        if item=='armor' and self.armor_level>=5:
            self.say('ARMOR LIMIT REACHED'); return
        if item=='dash' and self.dash_damage>=12:
            self.say('DASH POWER LIMIT REACHED'); return
        price=prices.get(item)
        if price is None:return
        if self.scrap<price:
            self.say('NOT ENOUGH SCRAP'); return
        self.scrap-=price
        if item=='sword': self.sword_damage+=1; self.say(f'SWORD DAMAGE {self.sword_damage}/6')
        elif item=='bow': self.bow_damage+=1; self.bow_speed=min(900,self.bow_speed+15); self.say(f'BOW DAMAGE {self.bow_damage}/5')
        elif item=='dash': self.dash_damage+=1; self.say(f'DASH POWER +1 — {self.dash_damage}')
        elif item=='supercharge': self.supercharge_unlocked=True; self.say('SUPER CHARGE UNLOCKED — HOLD BOW 2 SEC')
        elif item=='auto_attack':
            self.auto_attack_unlocked=True; self.auto_attack_enabled=False
            self.say('AUTO ATTACK UNLOCKED — TAP THE NEW BUTTON')
        elif item=='max_hp':
            self.max_health=min(200,self.max_health+20); self.health=min(self.max_health,self.health+20); self.say(f'MAX HEALTH {self.max_health}')
        elif item=='armor': self.armor_level+=1; self.say(f'ARMOR LEVEL {self.armor_level} — DAMAGE REDUCED')
        elif item=='bandage': self.medkits+=1; self.say('BANDAGE +1')
        elif item=='ammo': self.ammo+=24; self.say('ARROWS +24')
        elif item=='companion':
            self.companion_tokens+=1
            recruit_kind='archer' if self.companion_tokens%2 else 'swordsman'
            self.companions.append({'x':self.px-70,'y':72.0,'cool':1.0,'kind':recruit_kind,'hp':48,'max_hp':48,'vy':0.0,'grounded':True,'jump_count':0})
            self.say(f'{recruit_kind.upper()} RECRUITED — {self.companion_tokens}/8')
        elif item=='companion_upgrade':
            self.companion_level=getattr(self,'companion_level',1)+1
            self.say(f'COMPANIONS LEVEL {self.companion_level}/5 — DAMAGE & SPEED UP')
        self.save_progress()
    def enter_shop(self):
        """Switch to a walkable, enemy-free merchant floor."""
        if self.in_shop:
            return
        self.in_shop=True
        self.final_shop_battle=False
        self.bow_charge_t=0.0; self.bow_charge_fired=False
        self.shop_category='weapons' if hasattr(self,'shop_category') else 'weapons'
        self.fire_held=False; self.hit_held=False
        self.move=[0.0,0.0]
        self.world_w=1500
        self.platforms=[(0,0,self.world_w,72)]
        self.px=180; self.py=72; self.vx=self.vy=0.0
        self.grounded=True; self.jump_count=0; self.jump_latched=False; self.camera=0.0
        self.enemies=[]; self.pickups=[]; self.crates=[]
        self.projectiles=[]; self.enemy_projectiles=[]
        self.exit_x=self.world_w+500
        self.say('SAFE ROOM — WALK TO THE MERCHANT')
        self.save_progress()

    def rest_shop(self):
        if self.in_shop and not self.dead:
            self.health=self.max_health
            self.med_use_t=0.0
            # Companions recover completely whenever the player rests in the shop.
            for ally in self.companions:
                ally['max_hp']=48 + (getattr(self,'companion_level',1)-1)*4
                ally['hp']=ally['max_hp']
                ally['heal_cd']=0.0
            self.say('RESTED — PARTY HEALTH FULL')
            self.save_progress()

    def leave_shop(self):
        if not self.in_shop:return
        self.in_shop=False
        if self.level >= 150:
            self.won=True; self.say('CAMPAIGN COMPLETE — ASHFALL SAVED!'); self.save_progress(); return
        self.level+=1
        self.health=min(self.max_health,self.health+10); self.ammo+=8
        self.make_level(); self.save_progress()
    def use_med(self):
        if self.med_use_t>0:
            self.say('BANDAGE ALREADY IN USE'); return
        if self.medkits>0 and self.health<self.max_health and not self.dead:
            self.medkits-=1; self.med_use_t=5.0; self.say('BANDAGING — 5 SECONDS')
            root=self.parent; audio=getattr(root,'audio',None)
            if audio: audio.sfx('heal')
        else:self.say('NO BANDAGE' if self.medkits<=0 else 'HEALTH FULL')
    def dash(self):
        if self.dash_cd<=0 and not self.dead and not self.in_shop:
            direction=self.move[0] if abs(self.move[0])>.15 else self.facing
            self.facing=1 if direction>0 else -1
            self.dash_dir=self.facing
            self.dash_serial=getattr(self,'dash_serial',0)+1
            self.vx=direction*760; self.dash_t=.22; self.dash_cd=1.15
            self.invuln=max(self.invuln,.28)
            root=self.parent; audio=getattr(root,'audio',None)
            if audio: audio.sfx('dash')
    def _enemy_platform_index(self, enemy, enemy_w=34):
        """Return the platform currently supporting an enemy, or None."""
        if not enemy.get('grounded', False):
            return None
        ex, ey = enemy['x'], enemy['y']
        best = None; best_gap = 1e9
        for i, (x, y, w, h) in enumerate(self.platforms):
            top = y + h
            if x - enemy_w*.42 <= ex <= x + w + enemy_w*.42:
                gap = abs(ey-top)
                if gap < best_gap and gap <= 5:
                    best, best_gap = i, gap
        return best

    def _enemy_platform_graph(self, enemy, enemy_w=34):
        """Build directed, physics-checked platform transitions for this enemy."""
        platforms = self.platforms
        if not platforms:
            return [], []
        speed = max(35.0, float(enemy.get('speed', 80)))
        jump_v = float(enemy.get('jump_power', 625 if enemy.get('kind') != 'deep_drifter' else 555))
        gravity = 1050.0
        edges = [[] for _ in platforms]
        for i, a in enumerate(platforms):
            ax, ay, aw, ah = a; atop = ay + ah
            for j, b in enumerate(platforms):
                if i == j: continue
                bx, by, bw, bh = b; btop = by + bh
                rise = btop - atop
                # A higher landing must fit the actual ballistic jump envelope.
                if rise > 3:
                    disc = jump_v*jump_v - 2*gravity*rise
                    if disc <= 0: continue
                    flight = (jump_v + math.sqrt(disc))/gravity
                    horizontal_limit = speed * flight * 1.65 + aw*.5 + bw*.5
                    if abs((bx+bw*.5)-(ax+aw*.5)) > horizontal_limit: continue
                    # The target platform must be crossed while descending.
                    if flight < .12: continue
                    edges[i].append((j, 'up', flight))
                else:
                    # Lower/equal platforms can be reached by walking off or a short hop.
                    drop = max(0.0, -rise)
                    fall_time = math.sqrt(max(.05, 2*drop/gravity)) if drop else .25
                    horizontal_limit = speed * max(.45, fall_time + .35) + aw*.5 + bw*.5
                    if abs((bx+bw*.5)-(ax+aw*.5)) <= horizontal_limit:
                        edges[i].append((j, 'down', fall_time))
        return platforms, edges

    def _enemy_route_step(self, enemy, target_x, target_y, enemy_w=34):
        """Choose the next reachable platform toward a target using BFS."""
        platforms, graph = self._enemy_platform_graph(enemy, enemy_w)
        if not platforms: return None
        start = self._enemy_platform_index(enemy, enemy_w)
        if start is None: return None
        target_candidates = []
        for i, (x,y,w,h) in enumerate(platforms):
            top=y+h
            # Prefer the surface nearest the target's feet and horizontal position.
            score=abs(target_y-top)*1.15 + max(0,abs(target_x-(x+w*.5))-w*.5)*.42
            if x-36 <= target_x <= x+w+36: score -= 28
            target_candidates.append((score,i))
        goal=min(target_candidates)[1]
        if goal == start: return None
        queue=[start]; prev={start:None}; move_kind={}
        for node in queue:
            if node == goal: break
            # Progressing edges first, then short transitions.
            ordered=sorted(graph[node], key=lambda edge:(abs((platforms[edge[0]][0]+platforms[edge[0]][2]*.5)-target_x), edge[2]))
            for nxt,kind,duration in ordered:
                if nxt not in prev:
                    prev[nxt]=node; move_kind[nxt]=(kind,duration); queue.append(nxt)
        if goal not in prev: return None
        node=goal
        while prev[node] is not None and prev[node] != start: node=prev[node]
        kind,duration=move_kind[node]
        x,y,w,h=platforms[node]
        return {'index':node,'kind':kind,'x':clamp(target_x,x+enemy_w*.55,x+w-enemy_w*.55),
                'top':y+h,'duration':duration}

    def _platform_blocks_shot(self, x1, y1, x2, y2):
        """Line-of-sight test against solid platform rectangles."""
        steps=max(2,int(length(x2-x1,y2-y1)/18))
        for n in range(1,steps):
            t=n/steps; x=x1+(x2-x1)*t; y=y1+(y2-y1)*t
            for px,py,pw,ph in self.platforms:
                if px+2 < x < px+pw-2 and py+2 < y < py+ph-2:
                    return True
        return False

    def update(self,dt):
        dt=min(dt,.04)
        if self.boss_intro and not self.dead and not self.won:
            intro=self.boss_intro; intro['elapsed']+=dt
            duration=1.35
            t=clamp(intro['elapsed']/duration,0.0,1.0); eased=t*t*(3-2*t)
            if intro['phase']=='to_boss':
                self.camera=intro['start']+(intro['target']-intro['start'])*eased
                if t>=1.0: intro.update(phase='back_to_player',elapsed=0.0,start=self.camera,target=clamp(self.px-self.width/(2*max(1,self.scale)),0,max(0,self.world_w-self.width/max(1,self.scale))))
            else:
                self.camera=intro['start']+(intro['target']-intro['start'])*eased
                if t>=1.0: self.camera=intro['target']; self.boss_intro=None
            return
        if self.dead or self.won or self.paused:return
        self.world_time+=dt; self.swing_t=max(0,self.swing_t-dt); self.msg_t=max(0,self.msg_t-dt); self.attack_cd=max(0,self.attack_cd-dt); self.fire_cd=max(0,self.fire_cd-dt)
        self.combo_timer=max(0.0,self.combo_timer-dt)
        if self.combo_timer<=0:self.combo_count=0
        if self.final_shop_battle and not self.merchant_returned:
            self.merchant_return_t=max(0.0,self.merchant_return_t-dt)
            if self.merchant_return_t<=0:
                self.merchant_returned=True
                self.say('THE MERCHANT RETURNS FROM HIS SUPPLY RUN — HE HIDES!')
        if self.med_use_t>0:
            self.med_use_t=max(0,self.med_use_t-dt)
            if self.med_use_t==0:
                self.health=min(self.max_health,self.health+42); self.say('BANDAGE COMPLETE +42 HP')
        self.dash_cd=max(0,self.dash_cd-dt); self.dash_t=max(0,self.dash_t-dt); self.invuln=max(0,self.invuln-dt)
        if self.move[0]:self.facing=1 if self.move[0]>0 else -1
        self.drop_through_t=max(0.0,self.drop_through_t-dt)
        if self.drop_through_t<=0:
            self.drop_platform_top=None
        # Hold the movement joystick down to deliberately drop through the
        # elevated platform beneath the player. The ground floor remains solid.
        if self.move[1]<-.45 and self.grounded:
            standing_top=None
            for _x,_y,_w,_h in self.platforms:
                top=_y+_h
                if top>72.5 and abs(self.py-top)<3 and self.px+18>_x and self.px-18<_x+_w:
                    standing_top=top
                    break
            if standing_top is not None:
                self.drop_platform_top=standing_top
                self.drop_through_t=.24
                self.py-=8
                self.vy=-110
                self.grounded=False
        if self.dash_t<=0:
            move_scale=1.0
            on_ice=False
            for hazard in getattr(self,'hazards',[]):
                if hazard['x']-18 <= self.px <= hazard['x']+hazard['w']+18:
                    if hazard['kind'] in ('mud','water'): move_scale=min(move_scale,.62)
                    elif hazard['kind']=='ice': on_ice=True
            target_vx=self.move[0]*245*move_scale
            if on_ice: self.vx+=(target_vx-self.vx)*min(1.0,dt*2.0)
            else: self.vx=target_vx
        old_y=self.py; self.vy-=1050*dt
        self.px=clamp(self.px+self.vx*dt,20,self.world_w-20)
        self.py+=self.vy*dt; self.grounded=False
        if self.vy<=0:
            for x,y,w,h in self.platforms:
                # Platform tuples store the lower-left corner and full height.
                # The walkable surface is therefore y + h (72 px for the floor).
                top=y+h
                if self.drop_through_t>0 and top==self.drop_platform_top:
                    continue
                if self.px+18>x and self.px-18<x+w and old_y>=top and self.py<=top:
                    self.py=top; self.vy=0; self.grounded=True; self.jump_count=0
        if self.py< -100:self.damage_player(100)
        if self.move[1]>.45 and not self.jump_latched:
            if self.grounded or self.jump_count<2:
                self.vy=650 if self.jump_count==0 else 590
                self.grounded=False; self.jump_count+=1; self.jump_latched=True
        if self.move[1]<=.25:self.jump_latched=False
        self.environment_hit_cd=max(0.0,getattr(self,'environment_hit_cd',0.0)-dt)
        if not self.in_shop and self.py<=82 and self.environment_hit_cd<=0:
            for hazard in getattr(self,'hazards',[]):
                if not (hazard['x']-18 <= self.px <= hazard['x']+hazard['w']+18): continue
                kind=hazard['kind']
                if kind in ('thorns','rocks','fire','poison','crystal','grave','rift'):
                    hazard['cooldown']=max(0.0,hazard.get('cooldown',0.0)-dt)
                    if kind in ('thorns','crystal') or hazard['cooldown']<=0:
                        damage={'thorns':5,'rocks':7,'fire':8,'poison':4,'crystal':7,'grave':6,'rift':9}.get(kind,5)
                        self.damage_player(damage); self.environment_hit_cd=.85
                        hazard['cooldown']={'rocks':2.0,'fire':1.5,'poison':1.2,'grave':1.8,'rift':1.4}.get(kind,1.0)
                        break
        if not self.in_shop:
            if self.fire_held and self.weapon=='bow' and self.supercharge_unlocked and not self.bow_charge_fired:
                self.bow_charge_t=min(2.0,self.bow_charge_t+dt)
                if self.bow_charge_t>=2.0:
                    self.shoot(supercharge=True); self.bow_charge_fired=True
            elif self.fire_held and self.weapon=='bow' and not self.supercharge_unlocked:
                self.shoot()
            if self.hit_held and self.attack_cd<=0:self.melee()
            self.auto_attack_step()
        for crate in self.crates:
            if not crate.get('falling',False):
                continue
            old_y=crate['y']
            crate['vy']=crate.get('vy',0.0)-900.0*dt
            crate['y']+=crate['vy']*dt
            landed=False
            # Crates collide with every platform surface, not just the ground.
            if crate['vy']<=0:
                for sx,sy,sw,sh in self.platforms:
                    top=sy+sh
                    if sx-22<=crate['x']<=sx+sw+22 and old_y>=top and crate['y']<=top:
                        crate['y']=top; crate['vy']=0.0; landed=True; break
            if crate['y']<=72:
                crate['y']=72; crate['vy']=0.0; landed=True
            if landed:
                crate['falling']=False
        for item in self.pickups[:]:
            item['life']=item.get('life',55.0)-dt
            # Nearby loot gently homes toward the player, reducing missed drops on phones.
            mdx=self.px-item['x']; mdy=(self.py+22)-item['y']; md=length(mdx,mdy)
            if 48<md<165:
                item['vx']=item.get('vx',0.0)+(mdx/max(1.0,md))*520*dt
                item['vy']=item.get('vy',0.0)+(mdy/max(1.0,md))*520*dt
            item['vy']=item.get('vy',0.0)-850*dt
            item['x']+=item.get('vx',0.0)*dt
            item['y']+=item['vy']*dt
            item['vx']=item.get('vx',0.0)*max(0.0,1.0-dt*2.8)
            if item['y']<=72:
                item['y']=72; item['vy']=0.0
            if length(item['x']-self.px,item['y']-(self.py+22))<48:
                self.collect_pickup(item); self.pickups.remove(item)
            elif item['life']<=0:
                self.pickups.remove(item)
        for e in self.enemies[:]:
            kind=e['kind']
            discovered=(('boss_region_%02d'%int(e.get('region_id',self.region_index()))) if e.get('regional_boss') else (e.get('species') or e.get('bestiary_id') or ('boss_level_%03d'%(151 if e.get('final_boss') else self.level) if kind=='boss' else kind)))
            if discovered not in self.bestiary_seen:
                self.record_bestiary_encounter(e)
            enemy_h=116 if kind=='boss' else (78 if kind=='mini_boss' else (56 if kind in ('deep_drifter','nightmare') else 48))
            enemy_w=92 if kind=='boss' else (66 if kind=='mini_boss' else (42 if kind in ('deep_drifter','nightmare') else 34))
            e['cool']=max(0,e['cool']-dt); e['flash']=max(0,e['flash']-dt)
            e['shot_cd']=max(0,e['shot_cd']-dt)
            e['special_cd']=max(0,e['special_cd']-dt)
            e['jump_cd']=max(0,e.get('jump_cd',0)-dt)
            if kind=='mimic':
                e['mimic_jaw']=min(1.0,e.get('mimic_jaw',0.0)+dt*3.5)
                old_y=e['y']; e['vy']=e.get('vy',0.0)-980*dt; e['y']+=e['vy']*dt
                e['grounded']=False
                if e['vy']<=0:
                    for sx,sy,sw,sh in self.platforms:
                        top=sy+sh
                        if sx-18<=e['x']<=sx+sw+18 and old_y>=top and e['y']<=top:
                            e['y']=top; e['vy']=0.0; e['grounded']=True; break
                dx=self.px-e['x']; e['dir']=1 if dx>=0 else -1
                e['x']+=e['dir']*e['speed']*dt
                if e['grounded'] and e['jump_cd']<=0:
                    e['vy']=random.uniform(390,475); e['grounded']=False; e['jump_cd']=random.uniform(.62,.95)
                if abs(dx)<48 and abs(self.py-e['y'])<78 and e['cool']<=0:
                    self.damage_player(e['damage']); e['cool']=1.0
                e['x']=clamp(e['x'],18,self.world_w-18)
                continue
            if e.get('final_boss'):
                # The Regent attacks from the opening moment. Half HP awakens
                # its airborne wing phase; destroying both exposed wings starts phase three.
                if e.get('final_phase',1)==1 and e['hp']<=e['max']*.5:
                    e['final_phase']=2; e['phase2']=True
                    e['special_cd']=.8; e['float_phase']=0.0
                    e['speed']=max(e.get('speed',115),126)
                    self.say('PHASE 2 — THE REGENT TAKES FLIGHT! ATTACK ITS BODY!')
                elif e.get('final_phase',1)==2 and e['hp']<=e['max']*.25:
                    e['final_phase']=3; e['final_attack_index']=15
                    e['special_cd']=.45; e['speed']=max(e.get('speed',115),145)
                    e['shot_cd']=.65; e['phase2']=True
                    e['vy']=-90; e['grounded']=False
                    self.say('PHASE 3 — THE REGENT CRASHES DOWN! FINAL FORM!')
            elif kind in ('mini_boss','boss') and not e.get('phase2',False) and e['hp']<=e['max']*.5:
                e['phase2']=True; e['special_cd']=1.0
                self.say('BOSS ENRAGED — UNIQUE ATTACKS UNLEASHED!')

            # Shared platform physics: enemies fall off ledges, land on every
            # platform, and use the same bottom-coordinate convention as player.
            old_ey=e['y']
            if e.get('final_boss') and e.get('final_phase',1)==2:
                e['float_phase']=e.get('float_phase',0)+dt*1.65
                e['y']=max(160,min(205,self.py+115+math.sin(e['float_phase'])*20))
                e['vy']=0; e['grounded']=False
            elif kind=='skyrend':
                e['float_phase']=e.get('float_phase',0)+dt*2.2
                e['y']=max(145,min(390,self.py+115+math.sin(e['float_phase'])*48))
                e['vy']=0; e['grounded']=False
            else:
                e['vy']=e.get('vy',0.0)-1050*dt
                e['y']+=e['vy']*dt
                e['grounded']=False
            if kind!='skyrend' and e['vy']<=0:
                for px0,py0,pw0,ph0 in self.platforms:
                    top=py0+ph0
                    if e['x']+enemy_w*.42>px0 and e['x']-enemy_w*.42<px0+pw0 and old_ey>=top and e['y']<=top:
                        e['y']=top; e['vy']=0.0; e['grounded']=True
            if kind!='skyrend' and e['y'] < -120:
                e['y']=72; e['vy']=0.0; e['grounded']=True

            target_ally=min((a for a in self.companions
                             if length(a['x']-e['x'],a['y']-e['y'])<390),
                            key=lambda a:length(a['x']-e['x'],a['y']-e['y']),default=None)
            player_dx=self.px-e['x']; player_dy=self.py-e['y']
            remote=getattr(self,'remote_player',None)
            remote_valid=isinstance(remote,dict) and 'x' in remote and 'y' in remote and remote.get('hp',1)>0
            remote_dx=float(remote.get('x',0))-e['x'] if remote_valid else 1e9
            remote_dy=float(remote.get('y',72))-e['y'] if remote_valid else 1e9
            remote_dist=length(remote_dx,remote_dy) if remote_valid else 1e9
            ally_dist=length(target_ally['x']-e['x'],target_ally['y']-e['y']) if target_ally else 1e9
            player_dist=length(player_dx,player_dy)
            if remote_valid and remote_dist<min(ally_dist,player_dist) and remote_dist<390:
                dx=remote_dx; dy=remote_dy; e['_ally_target']=None; e['_remote_target']=remote
            elif target_ally and ally_dist<player_dist:
                dx=target_ally['x']-e['x']; dy=target_ally['y']-e['y']
                e['_ally_target']=target_ally; e['_remote_target']=None
            else:
                dx=player_dx; dy=player_dy; e['_ally_target']=None; e['_remote_target']=None
            center_d=length(dx,dy)
            e['dir']=1 if dx>0 else -1

            # Graph-based platform navigation. Routes are made only from jumps
            # that fit this creature's ballistic envelope; BFS finds a chain of
            # intermediate platforms instead of repeatedly jumping at an overhang.
            target_y = (remote.get('y',72) if e.get('_remote_target') is not None else
                        (e['_ally_target'].get('y',72) if e.get('_ally_target') is not None else self.py))
            if kind != 'skyrend' and not (e.get('final_boss') and e.get('final_phase',1)==2) and e['grounded']:
                route=self._enemy_route_step(e, dx+e['x'], target_y, enemy_w)
                e['_nav_route']=route
                if route and route['kind']=='up' and e['jump_cd']<=0:
                    e['perch_target_x']=route['x']
                    e['vx']=(1 if route['x']>e['x'] else -1)*e['speed']*.92
                    e['vy']=float(e.get('jump_power',625 if kind!='deep_drifter' else 555))
                    e['grounded']=False
                    e['jump_cd']=max(.72,min(1.55,route['duration']*.82))
                elif route and route['kind']=='down':
                    # Walk toward the edge of the current platform to drop to
                    # the lower route node; do not jump upward at a lower target.
                    e['perch_target_x']=route['x']
                elif not route and abs(target_y-e['y'])<=92:
                    e.pop('perch_target_x',None)
            elif kind != 'skyrend' and not (e.get('final_boss') and e.get('final_phase',1)==2) and not e['grounded'] and e.get('perch_target_x') is not None:
                delta=e['perch_target_x']-e['x']
                e['x']+=clamp(delta,-e['speed']*1.55*dt,e['speed']*1.55*dt)

            if kind in ('boss','mini_boss'):
                if center_d>(115 if kind=='boss' else 88):
                    e['x']+=e['dir']*e['speed']*dt
                if e['shot_cd']<=0 and center_d<(900 if kind=='boss' else 680):
                    sx=e['x']+e['dir']*42; sy=e['y']+65
                    shot_speed=330 if kind=='boss' else 285
                    vx=dx/max(1,center_d)*shot_speed; vy=(dy+25)/max(1,center_d)*shot_speed
                    self.enemy_projectiles.append([sx,sy,vx,vy,3.0,e['damage']])
                    e['shot_cd']=2.1 if kind=='boss' else 2.8
                if e.get('final_boss') and e['special_cd']<=0:
                    self._final_boss_unleash(e)
                elif e['special_cd']<=0 and center_d<(520 if kind=='boss' else 390) and not e.get('phase2',False):
                    e['x']+=e['dir']*min(190,max(0,abs(dx)-45))
                    e['special_cd']=4.0 if kind=='boss' else 4.8
                if e.get('phase2',False) and e['special_cd']<=0 and not e.get('final_boss'):
                    boss_id=e.get('boss_id',5)
                    # Boss 1: retain the original marked lightning strike/storm.
                    if boss_id==0:
                        if random.random()<.48:
                            self.boss_warnings.append({'x':self.px,'timer':1.0,'kind':'lightning','radius':48,'damage':24})
                            e['special_cd']=5.0
                        else:
                            self.boss_warnings.append({'x':self.px,'timer':1.0,'kind':'lightning','radius':48,'damage':22})
                            e['storm_left']=4; e['storm_timer']=.5; e['special_cd']=8.0
                    # Boss 2: quake launches several stones; each landing damages an area.
                    elif boss_id==1:
                        for ox in (-105,0,105):
                            self.boss_warnings.append({'x':clamp(self.px+ox,45,self.world_w-45),
                                'timer':1.05,'kind':'quake','radius':62,'damage':20})
                        e['special_cd']=6.4
                    # Boss 3: either a spread of small ball-lightning or one homing orb.
                    elif boss_id==2:
                        if random.random()<.58:
                            self.boss_warnings.append({'x':e['x'],'timer':.78,'kind':'ball','radius':38,'damage':0})
                            e['special_cd']=5.6
                        else:
                            self.boss_warnings.append({'x':e['x'],'timer':.85,'kind':'homing','radius':42,'damage':0})
                            e['special_cd']=6.5
                    # Boss 4: a rift wave crawls along the floor in staggered bursts.
                    elif boss_id==3:
                        for ox in (-190,-95,0,95,190):
                            self.boss_warnings.append({'x':clamp(self.px+ox,40,self.world_w-40),
                                'timer':1.0+abs(ox)*.0008,'kind':'rift','radius':48,'damage':18})
                        e['special_cd']=6.2
                    # Boss 5: marked soul chains erupt at the player's position in sequence.
                    elif boss_id==4:
                        for ox in (-70,0,70):
                            self.boss_warnings.append({'x':clamp(self.px+ox,45,self.world_w-45),
                                'timer':1.15,'kind':'soul','radius':58,'damage':22})
                        e['special_cd']=6.0
                    elif boss_id in range(5,15):
                        # Regions 6-14 have their own phase-two signature, never the final-boss summon.
                        regional_patterns={
                            5:('quake', 'stone'), 6:('ice', 'shard'),
                            7:('fire', 'burst'), 8:('water', 'surge'),
                            9:('poison', 'cloud'), 10:('ash', 'wave'),
                            11:('crystal', 'spikes'), 12:('grave', 'hands'),
                            13:('rift', 'wave'), 14:('fortress', 'volley')
                        }
                        signature=regional_patterns.get(boss_id,('quake','stone'))[0]
                        if signature in ('quake','ice','fire','water','poison','ash','crystal','grave','fortress'):
                            kind_map={'ice':'quake','fire':'lightning','water':'ball',
                                      'poison':'soul','ash':'rift','crystal':'ball','grave':'soul','fortress':'quake'}
                            warning_kind=kind_map.get(signature,signature)
                            for ox in (-120,0,120):
                                self.boss_warnings.append({'x':clamp(self.px+ox,45,self.world_w-45),
                                    'timer':1.0+abs(ox)*.0005,'kind':warning_kind,
                                    'radius':58,'damage':19 if signature!='poison' else 16})
                        else:
                            self.boss_warnings.append({'x':self.px,'timer':.9,'kind':'rift','radius':55,'damage':20})
                        e['special_cd']=6.0
                if e.get('phase2',False) and e.get('storm_left',0)>0:
                    e['storm_timer']-=dt
                    if e['storm_timer']<=0:
                        self.boss_warnings.append({'x':self.px,'timer':1.0,'kind':'lightning','radius':48,'damage':22})
                        e['storm_left']-=1; e['storm_timer']=.5
                if e.get('final_boss'):
                    if e.get('final_phase',1)==2:
                        e['x']+=e['dir']*e['speed']*.55*dt
                    elif e.get('final_phase',1)>=3:
                        e['x']+=e['dir']*e['speed']*.35*dt
                    e['x']=clamp(e['x'],90,self.world_w-90)
                reach=78 if kind=='boss' else 62
            elif kind=='skyrend':
                reach=38
            elif kind=='bowtorn':
                if e['grounded']:
                    e.pop('perch_target_x',None)
                # Hold an elevated firing lane; retreat only while staying on the perch.
                if center_d<300 and e['grounded']:
                    e['x']-=e['dir']*e['speed']*.72*dt
                elif center_d>470 and center_d<760 and e['grounded']:
                    e['x']+=e['dir']*e['speed']*.16*dt
                if center_d<e.get('detect_range',720)+120 and e['shot_cd']<=0:
                    sx=e['x']+e['dir']*22; sy=e['y']+34
                    if e.get('species')=='marsh_warden':
                        # Fast, agile swamp marksman: its shots wobble and are less accurate.
                        aim_dx=dx+random.uniform(-145,145)
                        aim_dy=dy+random.uniform(-95,95)
                        aim_len=max(1,(aim_dx*aim_dx+aim_dy*aim_dy)**.5)
                        vx=aim_dx/aim_len*360; vy=aim_dy/aim_len*360
                    else:
                        vx=dx/max(1,center_d)*390; vy=dy/max(1,center_d)*390
                    self.enemy_projectiles.append([sx,sy,vx,vy,2.4,e['damage']])
                    e['shot_cd']=e.get('cooldown_base',1.55)*(0.78 if e.get('agility',1.0)>1.0 else 1.0)
            elif center_d<720 and not (kind!='skyrend' and dy>68):
                speed=e['speed']
                if kind=='nightmare' and e['special_cd']<=0 and abs(dx)>100:
                    e['x']+=e['dir']*min(105,abs(dx)-55)
                    e['special_cd']=3.2
                else:
                    e['x']+=e['dir']*speed*dt

            e['x']=clamp(e['x'],enemy_w*.5,self.world_w-enemy_w*.5)
            reach=88 if kind=='boss' else (62 if kind=='mini_boss' else (54 if kind in ('deep_drifter','nightmare') else (38 if kind=='skyrend' else 44)))
            victim=e.get('_ally_target')
            remote_victim=e.get('_remote_target')
            victim_y=(victim['y'] if victim in self.companions else
                      float(remote_victim.get('y',72)) if isinstance(remote_victim,dict) else self.py)
            vertical_overlap=abs((victim_y+24.5)-(e['y']+enemy_h*.5)) < (49+enemy_h)*.5-5
            if abs(dx)<reach and vertical_overlap and abs(victim_y-e['y'])<62 and e['cool']<=0:
                if victim in self.companions and length(victim['x']-e['x'],victim['y']-e['y'])<reach+30:
                    victim['hp']=max(0,victim.get('hp',48)-max(2,int(e['damage']*.45)))
                elif isinstance(remote_victim,dict) and remote_victim.get('hp',0)>0:
                    remote_victim['hp']=max(0,int(remote_victim.get('hp',100))-e['damage'])
                    if remote_victim['hp']<=0: self.say('PLAYER 2 DOWN — WAITING FOR REVIVE')
                else:
                    self.damage_player(e['damage'])
                e['cool']=e.get('cooldown_base',1.05)*(1.12 if kind=='deep_drifter' else .72)
            # Sword dash is a forward body-check. Each enemy can be hit once per dash.
            if (not self.in_shop and self.weapon=='sword' and self.dash_t>0
                    and e.get('dash_tag')!=self.dash_serial
                    and abs(e['x']-self.px)<58 and vertical_overlap
                    and (e['x']-self.px)*self.dash_dir>-12):
                self._final_boss_player_hit(e,self.dash_damage,e['x'],e['y']+35)
                e['dash_tag']=self.dash_serial
                if e['hp']<=0:self.kill_enemy(e)
        # A dash is also a valid heavy impact for supply caches.
        if self.dash_t>0:
            for crate in self.crates[:]:
                if abs(crate['x']-self.px)<62 and (crate['x']-self.px)*self.dash_dir>-12:
                    crate['hp']-=max(2,self.dash_damage);
                    if crate['hp']<=0:self.break_crate(crate)
        for warning in self.boss_warnings[:]:
            warning['timer']-=dt
            if warning['timer']<=0:
                if warning['kind']=='quake':
                    # Stones rise visibly first, then fall and burst on landing.
                    for offset in (-22,0,22):
                        self.enemy_projectiles.append([warning['x']+offset,72.0,
                            random.uniform(-42,42),random.uniform(390,485),2.6,
                            warning['damage'],'rock',72.0,warning['radius']])
                elif warning['kind'] in ('ball','homing'):
                    source_x=warning['x']
                    source_y=next((b['y']+54 for b in self.enemies
                                   if b.get('kind') in ('boss','mini_boss') and b.get('phase2',False)
                                   and abs(b['x']-source_x)<90),145.0)
                    tx,ty=self.px,self.py+24
                    dd=max(1.0,length(tx-source_x,ty-source_y))
                    if warning['kind']=='ball':
                        base=math.atan2(ty-source_y,tx-source_x)
                        for angle in (-.34,-.17,0,.17,.34):
                            speed=285
                            self.enemy_projectiles.append([source_x,source_y,
                                math.cos(base+angle)*speed,math.sin(base+angle)*speed,
                                3.2,15,'ball',0.0,13])
                    else:
                        self.enemy_projectiles.append([source_x,source_y,
                            (tx-source_x)/dd*205,(ty-source_y)/dd*205,
                            4.0,24,'homing_orb',1.0,20])
                    self.boss_strikes.append({'x':source_x,'kind':'soul','timer':.22,'radius':warning['radius']})
                else:
                    if abs(self.px-warning['x'])<=warning['radius'] and (
                        warning['kind']=='lightning' or self.py<145 or warning['kind'] in ('rift','soul')
                    ):
                        self.damage_player(max(1,int(round(warning['damage']*{'easy':.82,'normal':1.0,'hard':1.45,'impossible':2.0}.get(self.difficulty,1.0)))))
                    self.boss_strikes.append({'x':warning['x'],'kind':warning['kind'],'timer':.34,'radius':warning['radius']})
                root=self.parent; audio=getattr(root,'audio',None)
                if audio: audio.sfx({'lightning':'lightning','ice':'ice_burst','quake':'quake','meteor':'meteor','shadow':'shadow_burst','rift':'shadow_burst','soul':'shadow_burst','ball':'lightning','homing':'lightning'}.get(warning['kind'],'lightning'))
                self.boss_warnings.remove(warning)
        for strike in self.boss_strikes[:]:
            strike['timer']-=dt
            if strike['timer']<=0:self.boss_strikes.remove(strike)
        # Companions are deliberately support units, not an army that clears the map.
        ally_count=len(self.companions)
        companion_level=getattr(self,'companion_level',1)
        for i,ally in enumerate(self.companions[:]):
            ally.setdefault('max_hp',48 + (companion_level-1)*4)
            ally.setdefault('hp',ally['max_hp'])
            ally.setdefault('vy',0.0); ally.setdefault('grounded',True)
            # Companion jump state mirrors the player's two-jump limit.
            ally.setdefault('jump_count',0)
            ally.setdefault('drop_through_t',0.0)
            ally.setdefault('drop_platform_top',None)
            ally['max_hp']=48 + (companion_level-1)*4
            ally['hp']=clamp(ally['hp'],0,ally['max_hp'])
            ally['cool']=max(0,ally.get('cool',0)-dt)
            ally['heal_cd']=max(0,ally.get('heal_cd',0)-dt)
            ally['swing_t']=max(0,ally.get('swing_t',0)-dt)
            is_archer=ally.get('kind')=='archer'
            floor_y=72.0
            offset=i-(ally_count-1)*.5
            slot=self.px-self.facing*(76+abs(offset)*42)
            low_health=ally['hp']<=ally['max_hp']*.35

            # Critical support behavior: at low health the companion abandons
            # combat and prioritizes reaching the player, even without bandages.
            # When healing items are available, one is used only after arrival.
            healing=low_health
            if low_health and self.medkits>0:
                if abs(self.px-ally['x'])<82 and abs(self.py-ally['y'])<115 and ally['heal_cd']<=0:
                    self.medkits-=1
                    ally['hp']=min(ally['max_hp'],ally['hp']+30)
                    ally['heal_cd']=5.0
                    self.say('COMPANION HEALED — BANDAGE -1')
                    low_health=ally['hp']<=ally['max_hp']*.35
                    healing=low_health
            # Keep combat inside a leash around the player; never chase enemies
            # across the entire level or abandon the player for distant targets.
            targets=[e for e in self.enemies
                     if length(e['x']-self.px,e['y']-self.py)<470
                     and length(e['x']-ally['x'],e['y']-ally['y'])<430]
            enemy_target=None if healing else min(targets,
                key=lambda e:length(e['x']-ally['x'],e['y']-ally['y']),default=None)
            target_x=slot
            target_y=self.py
            if healing:
                # Choose a rendezvous point near the player with the lowest
                # estimated danger from enemies, boss telegraphs and projectiles.
                rendezvous=[]
                for candidate_x in (self.px-105,self.px-65,self.px-25,
                                    self.px+25,self.px+65,self.px+105):
                    candidate_x=clamp(candidate_x,24,self.world_w-24)
                    risk=0.0
                    for foe in self.enemies:
                        d=length(foe['x']-candidate_x,foe['y']-self.py)
                        if d<210:
                            risk+=(210-d)*1.8
                    for shot in self.enemy_projectiles:
                        d=length(shot[0]-candidate_x,shot[1]-(self.py+25))
                        danger_radius=95 if len(shot)>6 and shot[6] in ('ball','homing_orb') else 62
                        if d<danger_radius:
                            risk+=(danger_radius-d)*2.5
                    for warning in self.boss_warnings:
                        d=abs(warning.get('x',candidate_x)-candidate_x)
                        if d<warning.get('radius',80)+35:
                            risk+=(warning.get('radius',80)+35-d)*2.2
                    # Keep the destination close to the player while avoiding danger.
                    travel=abs(candidate_x-ally['x'])*.22
                    player_distance=abs(candidate_x-self.px)*.8
                    rendezvous.append((risk+travel+player_distance,candidate_x))
                target_x=min(rendezvous,key=lambda item:item[0])[1]
                target_y=self.py
            elif enemy_target:
                enemy_dx=enemy_target['x']-ally['x']
                enemy_dist=length(enemy_dx,enemy_target['y']-(ally['y']+25))
                target_y=enemy_target['y']
                if is_archer:
                    # Archers hold a modest firing lane and spend the player's arrows.
                    target_x=enemy_target['x']-(155 if enemy_dx>0 else -155)
                    if abs(enemy_dx)<95: target_x=ally['x']
                    if enemy_dist<390 and ally['cool']<=0 and self.ammo>0:
                        self.ammo-=1
                        dd=max(1,enemy_dist)
                        self.projectiles.append([ally['x'],ally['y']+30,
                            enemy_dx/dd*520,(enemy_target['y']-(ally['y']+30))/dd*520,1.3,0.42])
                        ally['cool']=2.15
                else:
                    target_x=enemy_target['x']-(38 if enemy_dx>0 else -38)
                    if enemy_dist<92 and ally['cool']<=0:
                        # Low, slow melee damage: several companions should not melt bosses.
                        enemy_target['hp']-=0.65
                        enemy_target['flash']=.08
                        ally['cool']=1.05
                        ally['swing_t']=.18
                        ally['swing_dir']=1 if enemy_target['x']>=ally['x'] else -1
                        if enemy_target['hp']<=0:self.kill_enemy(enemy_target)

            # Follow / approach movement, with a firm leash around the player.
            if enemy_target and not healing:
                target_x=clamp(target_x,self.px-455,self.px+455)
            separation=0.0
            for j,other in enumerate(self.companions):
                if i==j: continue
                dx_sep=ally['x']-other['x']
                if abs(dx_sep)<38:
                    separation+=(-1 if dx_sep<0 else 1)*(38-abs(dx_sep))*.55
            desired=target_x+separation
            move_speed=255 if healing else (175 if enemy_target else 205)
            delta=clamp(desired-ally['x'],-move_speed*dt,move_speed*dt)
            ally['x']=clamp(ally['x']+delta,18,self.world_w-18)

            # Low-health companions may drop through an elevated platform only
            # while retreating to the player below. Healthy companions never do this.
            ally['drop_through_t']=max(0.0,ally.get('drop_through_t',0.0)-dt)
            if ally['drop_through_t']<=0:
                ally['drop_platform_top']=None
            if healing and self.py < ally['y']-65 and ally['grounded']:
                standing_top=None
                for _px,_py,_pw,_ph in self.platforms:
                    top=_py+_ph
                    if top>72.5 and abs(ally['y']-top)<3 and ally['x']+12>_px and ally['x']-12<_px+_pw:
                        standing_top=top
                        break
                if standing_top is not None:
                    ally['drop_platform_top']=standing_top
                    ally['drop_through_t']=.24
                    ally['y']-=8
                    ally['vy']=-110.0
                    ally['grounded']=False

            # Automatic double jump, using the same two-stage impulse as the player.
            # The second impulse is used only when the player / target is still above.
            if ally['grounded'] and target_y>ally['y']+65 and abs(target_x-ally['x'])<300:
                ally['vy']=650.0
                ally['grounded']=False
                ally['jump_count']=1
            elif (not ally['grounded'] and ally.get('jump_count',0)==1
                  and target_y>ally['y']+55 and ally['vy']<170.0
                  and abs(target_x-ally['x'])<340):
                ally['vy']=590.0
                ally['jump_count']=2

            ally['vy']-=1050*dt
            old_y=ally['y']
            ally['y']+=ally['vy']*dt
            ally['grounded']=False
            if ally['vy']<=0:
                for plat in self.platforms:
                    top=plat[1]+plat[3]
                    if ally.get('drop_through_t',0.0)>0 and top==ally.get('drop_platform_top'):
                        continue
                    if ally['x']+12>plat[0] and ally['x']-12<plat[0]+plat[2] and old_y>=top and ally['y']<=top:
                        ally['y']=top; ally['vy']=0.0; ally['grounded']=True
                        ally['jump_count']=0
            if ally['y']<72:
                ally['y']=72; ally['vy']=0.0; ally['grounded']=True; ally['jump_count']=0
            # A companion that falls far below the playable area is returned safely.
            if ally['y'] < -90:
                ally['x']=clamp(self.px-50,18,self.world_w-18); ally['y']=max(72,self.py); ally['vy']=0; ally['grounded']=True
            if ally['hp']<=0:
                self.say('COMPANION DOWN — REST AT THE NEXT SHOP')
                self.companions.remove(ally)

        for p in self.enemy_projectiles[:]:
            p[4]-=dt
            p_kind=p[6] if len(p)>6 else 'arrow'
            if p_kind=='homing_orb' and p[7]>0:
                p[7]=max(0.0,p[7]-dt)
                tx,ty=self.px,self.py+24
                dd=max(1.0,length(tx-p[0],ty-p[1]))
                desired_vx=(tx-p[0])/dd*235
                desired_vy=(ty-p[1])/dd*235
                p[2]+= (desired_vx-p[2])*min(1.0,dt*2.8)
                p[3]+= (desired_vy-p[3])*min(1.0,dt*2.8)
            if p_kind=='rock':
                p[3]-=900*dt
            old_px,old_py=p[0],p[1]
            p[0]+=p[2]*dt; p[1]+=p[3]*dt
            # Enemy arrows intentionally pierce platforms; this is a core ranged-enemy feature.
            if p_kind=='rock' and p[1]<=p[7]:
                p[1]=p[7]
                rr=p[8] if len(p)>8 else 62
                if abs(self.px-p[0])<=rr and abs(self.py-p[7])<115:
                    self.damage_player(p[5])
                self.boss_strikes.append({'x':p[0],'kind':'quake','timer':.30,'radius':rr})
                self.enemy_projectiles.remove(p)
                continue
            ally_hit=next((a for a in self.companions if length(p[0]-a['x'],p[1]-(a['y']+25))<(p[8] if len(p)>8 and p_kind in ('ball','homing_orb') else 23)),None)
            if ally_hit is not None:
                ally_hit['hp']=max(0,ally_hit.get('hp',48)-max(2,int((p[5] if len(p)>5 else 10)*.45)))
                self.enemy_projectiles.remove(p)
            elif isinstance(getattr(self,'remote_player',None),dict) and self.remote_player.get('hp',0)>0 and length(p[0]-self.remote_player.get('x',-9999),p[1]-(self.remote_player.get('y',72)+24))<27:
                self.remote_player['hp']=max(0,int(self.remote_player.get('hp',100))-(p[5] if len(p)>5 else 10))
                self.enemy_projectiles.remove(p)
            elif length(p[0]-self.px,p[1]-(self.py+24))<(p[8] if len(p)>8 and p_kind in ('ball','homing_orb') else 27):
                self.damage_player(p[5] if len(p)>5 else max(1,int(round(13*{'easy':.82,'normal':1.0,'hard':1.45,'impossible':2.0}.get(self.difficulty,1.0))))); self.enemy_projectiles.remove(p)
            elif p[4]<=0 or p[0]<0 or p[0]>self.world_w:
                self.enemy_projectiles.remove(p)
        for p in self.projectiles[:]:
            p[0]+=p[2]*dt; p[1]+=p[3]*dt; p[4]-=dt
            removed=False
            for e in self.enemies[:]:
                if length(p[0]-e['x'],p[1]-(e['y']+30))<48:
                    # The bow is a ranged weapon: full damage against ranged targets
                    # at distance, reduced damage up close and against melee hunters.
                    target_distance=length(e['x']-self.px,e['y']-self.py)
                    melee_kinds={'drifter','shiver','deep_drifter','nightmare','mini_boss','boss'}
                    enemy_kind=e.get('kind','drifter')
                    damage_scale=1.0 if (len(p)>5 and p[5]>1.0) else (0.50 if (target_distance<270 or enemy_kind in melee_kinds) else 1.0)
                    dealt=max(1,round(self.bow_damage*damage_scale*(p[5] if len(p)>5 else 1.0)))
                    if e.get('final_boss') and e.get('final_phase',1)==2:
                        self._final_boss_player_hit(e,dealt,p[0],p[1])
                    else:
                        self._final_boss_player_hit(e,dealt,e['x'],e['y']+30)
                    removed=True
                    if e['hp']<=0:self.kill_enemy(e)
                    break
            if not removed:
                for crate in self.crates[:]:
                    if length(p[0]-crate['x'],p[1]-(crate['y']+22))<34:
                        crate['hp']-=max(1,self.bow_damage); removed=True
                        if crate['hp']<=0:self.break_crate(crate)
                        break
            if removed or p[4]<=0 or p[0]<0 or p[0]>self.world_w:self.projectiles.remove(p)
        if (not self.sandbox_mode and not self.in_shop
                and not self.enemies and not self.clear_crates_spawned):
            self.clear_crates_spawned=True
            self.spawn_clear_crates()
        if not self.sandbox_mode and not self.in_shop and not self.enemies and self.portal_activated:
            if abs(self.px-self.exit_x)<92 and abs((self.py+35)-150)<155:
                self.enter_shop()
        camera_target=clamp(self.px-self.width/(2*max(1,self.scale)),0,max(0,self.world_w-self.width/max(1,self.scale)))
        self.camera += (camera_target-self.camera)*min(1.0,dt*4.8)
    def render_frame(self, dt):
        # Full Kivy canvas rebuilds are expensive on mobile; cap visual refresh
        # at 20 FPS while physics/input continue at 30 Hz.
        self._render_accum=getattr(self,'_render_accum',0.0)+min(max(dt,0.0),.1)
        if self._render_accum < 1.0/20.0:
            return
        self._render_accum %= 1.0/20.0
        if (not self.paused or self.menu_preview or self.boss_intro) and self.width >= 2 and self.height >= 2:
            self.draw_scene()
    @property
    def scale(self):return min(self.width/1000 if self.width else 1,self.height/560 if self.height else 1)
    def draw_scene(self):
        if self.width<2 or self.height<2:return
        s=self.scale; cam=self.camera; self.canvas.clear()
        palettes=[
            ((.055,.105,.075,1),(.24,.27,.19,1),(.48,.43,.27,1),(.35,.52,.20,.20)),
            ((.018,.055,.035,1),(.12,.20,.13,1),(.28,.39,.22,1),(.12,.42,.18,.22)),
            ((.025,.035,.065,1),(.16,.22,.24,1),(.34,.48,.48,1),(.12,.38,.55,.22)),
            ((.075,.035,.018,1),(.25,.15,.10,1),(.55,.30,.15,1),(.75,.28,.08,.22)),
            ((.035,.025,.055,1),(.19,.15,.22,1),(.43,.34,.48,1),(.58,.22,.72,.22)),
            ((.045,.035,.025,1),(.23,.18,.12,1),(.52,.38,.20,1),(.82,.48,.12,.20)),
            ((.025,.055,.09,1),(.15,.24,.31,1),(.48,.68,.78,1),(.32,.68,.92,.22)),
            ((.09,.025,.012,1),(.30,.12,.07,1),(.72,.30,.10,1),(.95,.18,.04,.24)),
            ((.015,.06,.075,1),(.10,.24,.28,1),(.28,.58,.62,1),(.08,.58,.72,.22)),
            ((.045,.055,.018,1),(.20,.24,.10,1),(.46,.52,.18,1),(.46,.72,.12,.22)),
            ((.07,.035,.018,1),(.28,.16,.09,1),(.58,.32,.13,1),(.86,.34,.06,.22)),
            ((.015,.045,.075,1),(.12,.22,.32,1),(.28,.66,.82,1),(.18,.72,.96,.24)),
            ((.035,.018,.055,1),(.20,.12,.25,1),(.52,.32,.60,1),(.62,.20,.82,.22)),
            ((.065,.012,.045,1),(.28,.08,.18,1),(.68,.18,.38,1),(.92,.08,.30,.24)),
            ((.018,.012,.035,1),(.13,.10,.20,1),(.42,.28,.55,1),(.68,.12,.92,.25))
        ]
        bg,stone,trim,glow=palettes[self.map_style]

        with self.canvas:
            Color(*bg); Rectangle(pos=self.pos,size=self.size)
            # Atmospheric moon / firelight halo, varying by region.
            Color(*glow); Ellipse(pos=(self.x+self.width*.68,self.y+self.height*.48),size=(self.width*.25,self.height*.42))
            # Menu gears are rendered only by GearWidget; avoid duplicating
            # dozens of animated line primitives in every gameplay frame.
            # deep layered ruins / distant glow
            for layer in range(3):
                par=.12+layer*.18; base=self.y+self.height*(.43+layer*.10)
                Color(.035+layer*.012,.048+layer*.012,.055+layer*.014,1)
                for i in range(-1,10):
                    bx=self.x+i*210*s-(cam*par% (210*s))
                    bh=(150+((i*71+layer*39)%130))*s
                    Rectangle(pos=(bx,base),size=(170*s,bh))
            # Region landmarks: keep the five chambers visually distinct.
            if self.map_style in (0,5,10):  # open plains, mine outskirts and ash wastes
                for i in range(8):
                    bx=self.x+i*180*s-(cam*.12%(180*s))
                    Color(.10,.22,.12,.75); Ellipse(pos=(bx-65*s,self.y+115*s),size=(190*s,100*s))
                    Color(.16,.29,.13,.95); Rectangle(pos=(bx+22*s,self.y+105*s),size=(18*s,100*s))
                    Color(.13,.34,.16,.95); Ellipse(pos=(bx-8*s,self.y+165*s),size=(78*s,88*s))
                    Color(.20,.42,.18,.90); Ellipse(pos=(bx+5*s,self.y+205*s),size=(52*s,55*s))
            elif self.map_style in (1,3,9,12,13):  # tangled woods, thornlands, bogs and cursed zones
                for i in range(9):
                    bx=self.x+i*150*s-(cam*.16%(150*s))
                    Color(.045,.12,.065,.95); Line(points=[bx,self.y+100*s,bx+8*s,self.y+260*s,bx-15*s,self.y+300*s],width=10*s)
                    Color(.08,.24,.11,.85); Line(points=[bx+6*s,self.y+190*s,bx-42*s,self.y+235*s,bx-55*s,self.y+225*s],width=6*s)
                    Line(points=[bx+7*s,self.y+220*s,bx+48*s,self.y+270*s,bx+61*s,self.y+260*s],width=6*s)
            elif self.map_style in (2,4,8,11):  # marsh ruins, caves, flooded and crystal caverns
                for i in range(8):
                    bx=self.x+i*145*s-(cam*.2%(145*s))
                    Color(.30,.17,.09,.65); Line(points=[bx,self.y+100*s,bx+8*s,self.y+210*s,bx+45*s,self.y+175*s],width=6*s)
            elif self.map_style in (6,7):  # frost and cinder fields
                for i in range(9):
                    bx=self.x+i*130*s-(cam*.18%(130*s))
                    Color(.12,.34,.19,.55); Line(points=[bx,self.y+95*s,bx+25*s,self.y+190*s,bx+55*s,self.y+220*s],width=4*s)
            else:  # demonic frontier and cursed fortress
                for i in range(8):
                    bx=self.x+i*150*s-(cam*.22%(150*s))
                    Color(.43,.16,.48,.48); Line(circle=(bx,self.y+180*s,24*s),width=4*s)
            # Low drifting ground haze.
            Color(.10,.12,.13,.16); Rectangle(pos=(self.x,self.y+100*s),size=(self.width,34*s))
            # platforms
            for x,y,w,h in self.platforms:
                sx=self.x+(x-cam)*s; sy=self.y+y*s
                if sx+w*s<self.x-10 or sx>self.right+10:continue
                Color(*stone); Rectangle(pos=(sx,sy),size=(w*s,h*s))
                Color(*trim); Rectangle(pos=(sx,sy+h*s-5*s),size=(w*s,5*s))
                Color(.08,.10,.10,.8)
                for k in range(int(w//65)):
                    xx=sx+(k*65+25)*s; Line(points=[xx,sy+4*s,xx+15*s,sy+23*s],width=1)
            # Distinctive ground feature props for the intermediate regions.
            for hazard in getattr(self,'hazards',[]):
                hx=self.x+(hazard['x']-cam)*s; hw=hazard['w']*s
                if hx+hw<self.x-20 or hx>self.right+20: continue
                kind=hazard['kind']
                if kind in ('mud','water'):
                    Color(.16,.29,.20,.88) if kind=='mud' else Color(.08,.30,.42,.88)
                    Ellipse(pos=(hx,self.y+70*s),size=(hw,15*s))
                    Color(.38,.54,.36,.65) if kind=='mud' else Color(.35,.78,.88,.65)
                    Line(ellipse=(hx+5*s,self.y+72*s,max(1,hw-10*s),9*s),width=1.5*s)
                elif kind=='ice':
                    Color(.45,.78,.91,.72)
                    Line(points=[hx,self.y+72*s,hx+hw*.25,self.y+83*s,hx+hw*.6,self.y+73*s,hx+hw,self.y+80*s],width=5*s)
                else:
                    palette={'thorns':(.22,.55,.18,1),'rocks':(.46,.40,.34,1),'fire':(.95,.28,.06,.9),
                             'poison':(.38,.72,.16,.85),'crystal':(.24,.80,.95,.9),'grave':(.48,.28,.62,.9),'rift':(.72,.12,.88,.9)}
                    Color(*palette.get(kind,(.7,.3,.2,1)))
                    if kind=='rocks':
                        Ellipse(pos=(hx+hw*.2,self.y+72*s),size=(hw*.24,hw*.18))
                        Ellipse(pos=(hx+hw*.58,self.y+72*s),size=(hw*.18,hw*.14))
                    elif kind=='fire':
                        for j in range(3): Ellipse(pos=(hx+hw*(.12+j*.28),self.y+72*s),size=(hw*.18,30*s))
                    elif kind in ('crystal','rift'):
                        Line(points=[hx,self.y+72*s,hx+hw*.25,self.y+115*s,hx+hw*.48,self.y+72*s,
                                     hx+hw*.72,self.y+105*s,hx+hw,self.y+72*s],width=4*s)
                    else:
                        for j in range(4):
                            Line(points=[hx+j*hw/4,self.y+72*s,hx+j*hw/4+hw*.08,self.y+96*s,
                                         hx+j*hw/4+hw*.16,self.y+72*s],width=3*s)
            # Bronze braziers along the continuous floor.
            for tx in (260,820,1420,2020):
                bx=self.x+(tx-cam)*s
                if self.x-30*s<bx<self.right+30*s:
                    Color(.30,.16,.06,.9); Rectangle(pos=(bx-4*s,self.y+100*s),size=(8*s,30*s))
                    Color(.95,.39,.10,.75); Ellipse(pos=(bx-10*s,self.y+128*s),size=(20*s,28*s))
                    Color(.95,.55,.18,.12); Ellipse(pos=(bx-26*s,self.y+118*s),size=(52*s,60*s))
            # Central location-themed gate. It stays dormant until every hostile
            # is defeated, then the split leaves swing open around a bright portal.
            ex=self.x+(self.exit_x-cam)*s
            gate_open=not bool(self.enemies)
            portal_active=bool(getattr(self,'portal_activated',False))
            gate_palettes=[(.20,.78,.42),(.22,.62,.48),(.26,.66,.30),(.55,.72,.24),(.64,.42,.20),(.75,.40,.18),(.42,.72,.90),(.92,.38,.16),(.18,.65,.78),(.48,.72,.28),(.78,.32,.16),(.25,.78,.86),(.52,.38,.72),(.72,.20,.82),(.78,.55,.24)]
            gr,gg,gb=gate_palettes[max(0,min(14,int(self.map_style)))]
            Color(gr*.35,gg*.35,gb*.35,.96)
            RoundedRectangle(pos=(ex-66*s,self.y+70*s),size=(132*s,174*s),radius=[14*s])
            Color(.10,.075,.055,1); RoundedRectangle(pos=(ex-53*s,self.y+77*s),size=(106*s,157*s),radius=[10*s])
            if gate_open:
                Color(gr,gg,gb,.48 if portal_active else .28); Ellipse(pos=(ex-43*s,self.y+83*s),size=(86*s,140*s))
                Color(min(1,gr+.28),min(1,gg+.28),min(1,gb+.28),1 if portal_active else .95); Line(ellipse=(ex-36*s,self.y+88*s,72*s,128*s),width=(6 if portal_active else 4)*s)
            else:
                Color(gr*.55,gg*.55,gb*.55,.72); Rectangle(pos=(ex-43*s,self.y+82*s),size=(86*s,145*s))
                Color(gr,gg,gb,.85); Line(points=[ex-34*s,self.y+91*s,ex-34*s,self.y+214*s,ex+34*s,self.y+214*s,ex+34*s,self.y+91*s],width=3*s)
                for gy in range(0,5): Line(points=[ex-39*s,self.y+(104+gy*25)*s,ex+39*s,self.y+(104+gy*25)*s],width=2*s)
            Color(.72,.53,.27,1); Line(points=[ex-62*s,self.y+76*s,ex-62*s,self.y+229*s,ex-38*s,self.y+251*s,ex+38*s,self.y+251*s,ex+62*s,self.y+229*s,ex+62*s,self.y+76*s],width=5*s)
            Color(.95,.72,.34,.95); Ellipse(pos=(ex-8*s,self.y+236*s),size=(16*s,16*s))
            # The first region teaches the portal interaction directly above the gate.
            if self.level<=10 and gate_open and not portal_active:
                self.portal_hint.text='УДАРЬ, ЧТОБЫ ПРОЙТИ'
                self.portal_hint.size=(220*s,34*s)
                self.portal_hint.pos=(ex-110*s,self.y+255*s)
                self.portal_hint.font_size=max(11,18*s)
                self.portal_hint.opacity=1
            else:
                self.portal_hint.opacity=0
            # Breakable supply caches: visible, solid containers placed throughout the level.
            for crate in self.crates:
                cx=self.x+(crate['x']-cam)*s; cy=self.y+crate['y']*s
                region=int(crate.get('region',self.region_index()))%15
                chest_palette=[(.34,.19,.08),(.24,.31,.18),(.19,.28,.14),(.35,.22,.12),(.25,.23,.20),(.32,.27,.19),(.48,.68,.78),(.42,.20,.10),(.16,.31,.35),(.25,.32,.18),(.36,.29,.20),(.18,.37,.40),(.25,.24,.31),(.31,.14,.27),(.29,.29,.31)]
                accent_palette=[(.86,.61,.25),(.48,.72,.35),(.36,.58,.29),(.80,.48,.20),(.63,.62,.56),(.83,.65,.36),(.77,.94,1.0),(.98,.34,.12),(.28,.83,.88),(.58,.78,.28),(.91,.67,.29),(.37,.95,.94),(.62,.60,.77),(.91,.31,.68),(.78,.76,.69)]
                body=chest_palette[region]; accent=accent_palette[region]
                Color(*body,1); RoundedRectangle(pos=(cx-22*s,cy),size=(44*s,34*s),radius=[4*s])
                Color(*accent,1); Line(rectangle=(cx-22*s,cy,44*s,34*s),width=2.2*s)
                Color(*accent,1); Rectangle(pos=(cx-3*s,cy), size=(6*s,34*s)); Line(points=[cx-20*s,cy+25*s,cx+20*s,cy+25*s],width=3*s)
                # Regional ornaments: ice spikes, swamp growth, crystal facets, ash/fire studs.
                if region==6:
                    for off in (-15,-5,7,16): Line(points=[cx+off*s,cy+31*s,cx+(off-3)*s,cy+43*s,cx+(off+2)*s,cy+35*s],width=2.6*s)
                elif region in (1,9):
                    for off in (-14,0,14): Ellipse(pos=(cx+(off-3)*s,cy+28*s),size=(7*s,10*s))
                elif region==11:
                    for off in (-13,0,13): Line(points=[cx+off*s,cy+30*s,cx+(off+5)*s,cy+41*s,cx+(off+9)*s,cy+30*s],width=2.6*s)
                elif region in (7,10):
                    for off in (-14,14): Ellipse(pos=(cx+(off-3)*s,cy+27*s),size=(6*s,6*s))
                else:
                    Line(points=[cx-16*s,cy+30*s,cx-10*s,cy+36*s,cx-4*s,cy+30*s],width=2*s)
                Color(.9,.22,.12,1); Rectangle(pos=(cx-18*s,cy-7*s),size=(36*s*max(0,crate['hp']/crate['max']),3*s))
            # Pickups: floating, glowing models with larger silhouettes for mobile screens.
            bob=math.sin(self.world_time*3.0)*3*s
            for item in self.pickups:
                sx=self.x+(item['x']-cam)*s; sy=self.y+item['y']*s+bob
                kind=item['kind']
                Color(.98,.72,.28,.18); Ellipse(pos=(sx-19*s,sy-19*s),size=(38*s,38*s))
                Color(.01,.015,.018,.55); Ellipse(pos=(sx-13*s,self.y+(item['y']-8)*s),size=(26*s,7*s))
                if kind in ('companion','companion_swordsman','companion_archer'):
                    if kind=='companion_archer': Color(.30,.72,.98,1)
                    else: Color(.92,.62,.25,1)
                    Ellipse(pos=(sx-9*s,sy-9*s),size=(18*s,18*s))
                    Color(.95,.88,.62,1); Line(circle=(sx,sy,11*s),width=2*s)
                elif kind=='ammo':
                    # Three unmistakable arrows, with shafts, fletching and metal tips.
                    for off in (-6,0,6):
                        Color(.42,.25,.10,1); Line(points=[sx-11*s,sy-10*s+off*s,sx+8*s,sy+9*s+off*s],width=3*s)
                        Color(.91,.83,.63,1); Line(points=[sx+8*s,sy+9*s+off*s,sx+14*s,sy+15*s+off*s],width=2*s)
                        Color(.68,.22,.13,1); Line(points=[sx-12*s,sy-11*s+off*s,sx-6*s,sy-5*s+off*s],width=2.5*s)
                elif kind=='med':
                    Color(.20,.025,.025,1); RoundedRectangle(pos=(sx-13*s,sy-13*s),size=(26*s,26*s),radius=[4*s])
                    Color(.67,.12,.10,1); RoundedRectangle(pos=(sx-10*s,sy-10*s),size=(20*s,20*s),radius=[3*s])
                    Color(.96,.88,.73,1); Rectangle(pos=(sx-3*s,sy-8*s),size=(6*s,16*s)); Rectangle(pos=(sx-8*s,sy-3*s),size=(16*s,6*s))
                    Color(1,.96,.86,1); Line(rectangle=(sx-10*s,sy-10*s,20*s,20*s),width=1.5*s)
                elif kind=='relic':
                    Color(.12,.34,.31,1); Ellipse(pos=(sx-15*s,sy-15*s),size=(30*s,30*s))
                    Color(.32,.91,.77,1); Line(points=[sx,sy+16*s,sx+12*s,sy+3*s,sx+8*s,sy-12*s,sx-8*s,sy-12*s,sx-12*s,sy+3*s,sx,sy+16*s],width=3.5*s)
                    Color(.91,1,.88,1); Line(points=[sx,sy+11*s,sx+4*s,sy+2*s,sx,sy-8*s,sx-4*s,sy+2*s,sx,sy+11*s],width=2*s)
                else:
                    Color(.25,.15,.07,1); RoundedRectangle(pos=(sx-14*s,sy-11*s),size=(28*s,22*s),radius=[3*s])
                    Color(.78,.49,.18,1); RoundedRectangle(pos=(sx-11*s,sy-8*s),size=(22*s,16*s),radius=[2*s])
                    Color(1,.82,.43,1); Line(rectangle=(sx-11*s,sy-8*s,22*s,16*s),width=1.8*s)
                    Ellipse(pos=(sx-7*s,sy-4*s),size=(4*s,4*s)); Ellipse(pos=(sx+3*s,sy-4*s),size=(4*s,4*s))
            # Regional boss anatomy is the visual foundation for every ordinary creature.
            for e in self.enemies:
                sx=self.x+(e['x']-cam)*s; sy=self.y+e['y']*s; kind=e['kind']
                if kind=='mimic':
                    # Animated treasure chest creature: hinged upper jaw, teeth,
                    # glowing eyes and little legs make the ambush unmistakable.
                    region=int(e.get('region',self.region_index()))%15
                    mimic_body=[(.24,.105,.035),(.16,.23,.12),(.13,.20,.10),(.29,.13,.055),(.18,.17,.15),(.27,.20,.12),(.34,.53,.64),(.32,.10,.045),(.10,.24,.27),(.17,.23,.12),(.29,.20,.12),(.10,.28,.31),(.18,.17,.24),(.25,.08,.20),(.20,.20,.22)][region]
                    mimic_trim=[(.72,.39,.10),(.42,.64,.28),(.34,.52,.24),(.78,.39,.15),(.55,.53,.47),(.75,.56,.27),(.82,.96,1.0),(.96,.30,.08),(.24,.75,.80),(.52,.72,.24),(.86,.57,.20),(.31,.92,.92),(.57,.53,.72),(.85,.24,.62),(.70,.68,.62)][region]
                    Color(*mimic_body,1); RoundedRectangle(pos=(sx-25*s,sy),size=(50*s,34*s),radius=[5*s])
                    Color(*mimic_trim,1); Line(rectangle=(sx-25*s,sy,50*s,34*s),width=3*s)
                    Color(*mimic_trim,1); Rectangle(pos=(sx-3*s,sy),size=(6*s,30*s))
                    if region==6:
                        for off in (-18,-8,8,18): Line(points=[sx+off*s,sy+31*s,sx+(off-3)*s,sy+49*s,sx+(off+3)*s,sy+34*s],width=3*s)
                    elif region==11:
                        for off in (-18,0,18): Line(points=[sx+off*s,sy+31*s,sx+(off+6)*s,sy+47*s,sx+(off+12)*s,sy+31*s],width=3*s)
                    elif region in (1,9):
                        for off in (-17,0,17): Ellipse(pos=(sx+(off-4)*s,sy+29*s),size=(8*s,10*s))
                    jaw=e.get('mimic_jaw',0.0)
                    Color(.30,.075,.035,1); RoundedRectangle(pos=(sx-25*s,sy+29*s+jaw*13*s),size=(50*s,17*s),radius=[4*s])
                    Color(.95,.83,.57,1)
                    for tooth in (-16,-7,7,16):
                        Line(points=[sx+tooth*s,sy+43*s+jaw*13*s,sx+(tooth+3)*s,sy+35*s+jaw*13*s],width=2.5*s)
                    Color(1,.12,.04,1); Ellipse(pos=(sx-13*s,sy+18*s),size=(7*s,7*s)); Ellipse(pos=(sx+6*s,sy+18*s),size=(7*s,7*s))
                    Color(.12,.045,.02,1); Line(points=[sx-16*s,sy,sx-20*s,sy-7*s,sx-8*s,sy,sx+8*s,sy,sx+20*s,sy-7*s,sx+16*s,sy],width=3*s)
                    Color(.08,.02,.02,1); Rectangle(pos=(sx-25*s,sy+52*s),size=(50*s,4*s))
                    Color(.95,.22,.10,1); Rectangle(pos=(sx-25*s,sy+52*s),size=(50*s*max(0,e['hp']/max(1,e['max'])),4*s))
                    continue
                if kind not in ('boss','mini_boss'):
                    # Keep ordinary monsters visually restrained and readable:
                    # distinct proven archetypes, not oversized boss ornaments.
                    bw,bh=(46,54) if kind=='skyrend' else ((42,56) if kind in ('deep_drifter','nightmare') else (34,48))
                    species=e.get('species',kind)
                    palette=self.REGION_ENEMY_DATA.get(species,('drifter',4,70,12,(.43,.25,.20,1)))[4]
                    if e['flash']>0: Color(1,.55,.35,1)
                    else: Color(*palette)
                    RoundedRectangle(pos=(sx-bw*.5*s,sy),size=(bw*s,bh*s),radius=[7*s])
                    if kind=='skyrend':
                        Color(.10,.30,.34,1); Line(points=[sx-15*s,sy+28*s,sx-42*s,sy+48*s,sx-24*s,sy+13*s],width=7*s); Line(points=[sx+15*s,sy+28*s,sx+42*s,sy+48*s,sx+24*s,sy+13*s],width=7*s)
                        Color(.35,.95,.94,1); Ellipse(pos=(sx-12*s,sy+32*s),size=(8*s,8*s)); Ellipse(pos=(sx+4*s,sy+32*s),size=(8*s,8*s))
                    elif kind=='bowtorn':
                        Color(.16,.12,.10,1); Ellipse(pos=(sx-13*s,sy+bh*s-12*s),size=(26*s,20*s))
                        Color(.72,.58,.35,1); Line(points=[sx+8*s,sy+18*s,sx+28*s,sy+43*s],width=2*s)
                    elif kind=='shiver':
                        Color(.70,.91,.96,1); Line(points=[sx-10*s,sy+bh*s-4*s,sx-20*s,sy+bh*s+13*s,sx-5*s,sy+bh*s+6*s],width=3*s); Line(points=[sx+10*s,sy+bh*s-4*s,sx+20*s,sy+bh*s+13*s,sx+5*s,sy+bh*s+6*s],width=3*s)
                        Color(.12,.82,.96,1); Ellipse(pos=(sx-10*s,sy+31*s),size=(7*s,7*s)); Ellipse(pos=(sx+3*s,sy+31*s),size=(7*s,7*s))
                    elif kind=='deep_drifter':
                        Color(.12,.10,.09,1); Ellipse(pos=(sx-21*s,sy+bh*s-18*s),size=(42*s,24*s)); Color(.75,.35,.18,1); Ellipse(pos=(sx-11*s,sy+35*s),size=(7*s,7*s)); Ellipse(pos=(sx+5*s,sy+35*s),size=(7*s,7*s))
                    elif kind=='nightmare':
                        Color(.10,.035,.13,1); Line(points=[sx-12*s,sy+bh*s-7*s,sx-23*s,sy+bh*s+13*s,sx-5*s,sy+bh*s+4*s],width=3*s); Line(points=[sx+12*s,sy+bh*s-7*s,sx+23*s,sy+bh*s+13*s,sx+5*s,sy+bh*s+4*s],width=3*s)
                        Color(.95,.18,.42,1); Ellipse(pos=(sx-10*s,sy+36*s),size=(6*s,6*s)); Ellipse(pos=(sx+4*s,sy+36*s),size=(6*s,6*s))
                    else:
                        Color(.16,.12,.10,1); Ellipse(pos=(sx-13*s,sy+bh*s-15*s),size=(26*s,18*s)); Color(.83,.56,.31,1); Ellipse(pos=(sx-9*s,sy+31*s),size=(6*s,6*s)); Ellipse(pos=(sx+3*s,sy+31*s),size=(6*s,6*s))
                    seed=sum((i+1)*ord(ch) for i,ch in enumerate(species)); ac=palette
                    Color(max(.08,ac[0]*.72),max(.08,ac[1]*.72),max(.08,ac[2]*.72),1)
                    if seed%4==0:
                        Line(points=[sx-9*s,sy+bh*s-5*s,sx-17*s,sy+bh*s+7*s,sx-4*s,sy+bh*s+2*s],width=2.5*s)
                        Line(points=[sx+9*s,sy+bh*s-5*s,sx+17*s,sy+bh*s+7*s,sx+4*s,sy+bh*s+2*s],width=2.5*s)
                    elif seed%4==1:
                        for j in range(3):
                            xx=sx+(-8+j*8)*s; yy=sy+(bh-8+j%2*3)*s
                            Line(points=[xx-4*s,yy,xx,yy+8*s,xx+4*s,yy],width=2.2*s)
                    elif seed%4==2:
                        Line(points=[sx-14*s,sy+bh*.62*s,sx-23*s,sy+bh*.78*s],width=2.5*s)
                        Line(points=[sx+14*s,sy+bh*.62*s,sx+23*s,sy+bh*.78*s],width=2.5*s)
                    else:
                        Line(points=[sx,sy+bh*s-2*s,sx-4*s,sy+bh*s+9*s,sx+4*s,sy+bh*s+9*s,sx,sy+bh*s-2*s],width=2.5*s)
                    Color(.08,.02,.02,1); Rectangle(pos=(sx-22*s,sy+bh*s+7*s),size=(44*s,4*s))
                    Color(.85,.18,.12,1); Rectangle(pos=(sx-22*s,sy+bh*s+7*s),size=(44*s*max(0,e['hp']/max(1,e['max'])),4*s))
                    continue
                if e['flash']>0: Color(1,.55,.35,1)
                elif kind=='mini_boss':
                    boss_palette=[(.34,.18,.12,1),(.18,.36,.52,1),(.24,.16,.42,1),(.48,.22,.10,1),(.20,.42,.28,1)]
                    Color(*boss_palette[e.get('boss_id',0)%len(boss_palette)])
                else: Color(.035,.018,.055,1)
                bw,bh=(92,116) if kind=='boss' else (66,78)
                RoundedRectangle(pos=(sx-bw*.5*s,sy),size=(bw*s,bh*s),radius=[8*s])
                if kind=='boss':
                    if e.get('final_boss') and e.get('final_phase',1)==2:
                        # Broad violet wings are deliberately exposed hit targets.
                        pulse=.65+.35*abs(math.sin(self.world_time*7))
                        Color(.48,.12,.78,pulse)
                        Line(points=[sx-28*s,sy+bh*s-2*s,sx-88*s,sy+bh*s+62*s,sx-66*s,sy+bh*s+96*s,sx-18*s,sy+bh*s+42*s],width=9*s)
                        Line(points=[sx+28*s,sy+bh*s-2*s,sx+88*s,sy+bh*s+62*s,sx+66*s,sy+bh*s+96*s,sx+18*s,sy+bh*s+42*s],width=9*s)
                        Color(.88,.52,1,pulse)
                        for k in range(5):
                            spark_x=sx+math.sin(self.world_time*3+k*1.7)*(48+12*k)*s
                            spark_y=sy+bh*s+(35+((k*17)%55)+math.cos(self.world_time*4+k)*8)*s
                            Ellipse(pos=(spark_x-2.5*s,spark_y-2.5*s),size=(5*s,5*s))
                    Color(.035,.018,.055,1); Ellipse(pos=(sx-48*s,sy+bh*s-44*s),size=(96*s,58*s))
                    Color(.20,.08,.24,1)
                    Line(points=[sx-32*s,sy+bh*s-18*s,sx-58*s,sy+bh*s+30*s,sx-18*s,sy+bh*s+12*s],width=8*s)
                    Line(points=[sx+32*s,sy+bh*s-18*s,sx+58*s,sy+bh*s+30*s,sx+18*s,sy+bh*s+12*s],width=8*s)
                    Color(.95,.12,.38,1); Ellipse(pos=(sx-22*s,sy+72*s),size=(13*s,13*s)); Ellipse(pos=(sx+9*s,sy+72*s),size=(13*s,13*s))
                    Color(.55,.18,.68,1); Line(points=[sx-35*s,sy+42*s,sx-48*s,sy+4*s,sx-18*s,sy+15*s],width=6*s); Line(points=[sx+35*s,sy+42*s,sx+48*s,sy+4*s,sx+18*s,sy+15*s],width=6*s)
                    boss_seed=int(e.get('boss_variant',e.get('boss_id',0))); side=-1 if boss_seed%2 else 1
                    Color(.45+.04*(boss_seed%5),.18+.035*(boss_seed%7),.32+.04*(boss_seed%4),1)
                    Line(points=[sx,sy+bh*s+52*s,sx+side*(42+boss_seed%31)*s,sy+bh*s+(78+boss_seed%27)*s,sx+side*18*s,sy+bh*s+65*s],width=(5+boss_seed%5)*s)
                    Line(points=[sx,sy+bh*s+48*s,sx-side*(38+boss_seed%29)*s,sy+bh*s+(72+boss_seed%33)*s,sx-side*14*s,sy+bh*s+62*s],width=(4+boss_seed%6)*s)
                else:
                    Color(.12,.055,.045,1); Ellipse(pos=(sx-34*s,sy+bh*s-28*s),size=(68*s,38*s))
                    Color(.20,.11,.08,1); Line(points=[sx-22*s,sy+bh*s-8*s,sx-42*s,sy+bh*s+24*s,sx-10*s,sy+bh*s+9*s],width=7*s); Line(points=[sx+22*s,sy+bh*s-8*s,sx+42*s,sy+bh*s+24*s,sx+10*s,sy+bh*s+9*s],width=7*s)
                    Color(.98,.34,.12,1); Ellipse(pos=(sx-15*s,sy+43*s),size=(11*s,11*s)); Ellipse(pos=(sx+4*s,sy+43*s),size=(11*s,11*s))
                Color(.08,.02,.02,1); Rectangle(pos=(sx-22*s,sy+bh*s+7*s),size=(44*s,4*s))
                Color(.85,.18,.12,1); Rectangle(pos=(sx-22*s,sy+bh*s+7*s),size=(44*s*max(0,e['hp']/max(1,e['max'])),4*s))
            # Boss health bar appears only in the final arena.
            boss=next((e for e in self.enemies if e['kind'] in ('boss','mini_boss')),None)
            if boss:
                bw=self.width*(.48 if boss['kind']=='boss' else .34); bx=self.x+(self.width-bw)*.5; by=self.top-91*s
                Color(.035,.012,.025,.92); RoundedRectangle(pos=(bx,by),size=(bw,13*s),radius=[5*s])
                Color((.72,.08,.26,1) if boss['kind']=='boss' else (.88,.38,.12,1)); RoundedRectangle(pos=(bx+2*s,by+2*s),size=((bw-4*s)*max(0,boss['hp']/boss['max']),9*s),radius=[4*s])
                Color(.95,.72,.78,1); Line(rectangle=(bx,by,bw,13*s),width=1.2*s)
            # Clearly telegraphed boss attacks: flashing danger outlines, then impact effects.
            for warning in self.boss_warnings:
                wx=self.x+(warning['x']-cam)*s; wy=self.y+72*s; pulse=.45+.55*abs(math.sin(self.world_time*18))
                colors={'lightning':(1,.92,.28,pulse),'ice':(.25,.82,1,pulse),
                    'quake':(1,.48,.12,pulse),'meteor':(1,.24,.08,pulse),
                    'shadow':(.72,.20,.95,pulse),'rift':(.30,.95,.72,pulse),
                    'soul':(.88,.28,.92,pulse),'ball':(.18,.88,1,pulse),'homing':(.82,.25,1,pulse)}
                Color(*colors.get(warning['kind'],(1,1,1,pulse)))
                rr=warning['radius']*s
                if warning['kind']=='lightning':
                    # Flickering full-height bolt silhouette marks the exact target for one second.
                    Line(points=[wx, self.top-18*s, wx-13*s, self.y+270*s, wx+10*s, self.y+205*s, wx, wy+7*s],width=3*s)
                    Line(points=[wx-rr,wy+4*s,wx-rr,wy+20*s,wx+rr,wy+20*s,wx+rr,wy+4*s],width=2*s)
                else:
                    Line(ellipse=(wx-rr,wy-8*s,rr*2,rr*.55),width=2.5*s)
                    Line(points=[wx-rr,wy,wx+rr,wy],width=1.5*s)
            for strike in self.boss_strikes:
                wx=self.x+(strike['x']-cam)*s; alpha=min(1,strike['timer']*4)
                if strike['kind']=='lightning':
                    Color(1,.96,.62,alpha); Line(points=[wx,self.y+self.height*.96,wx-12*s,self.y+260*s,wx+9*s,self.y+205*s,wx,self.y+72*s],width=7*s)
                    Color(.75,.88,1,alpha); Line(points=[wx,self.y+self.height*.96,wx-12*s,self.y+260*s,wx+9*s,self.y+205*s,wx,self.y+72*s],width=2*s)
                else:
                    Color(1,.55,.18,alpha) if strike['kind'] in ('quake','meteor') else (Color(.30,.95,.72,alpha) if strike['kind']=='rift' else (Color(.88,.28,.92,alpha) if strike['kind']=='soul' else (Color(.36,.72,1,alpha) if strike['kind']=='ice' else Color(.65,.20,.9,alpha))))
                    Line(ellipse=(wx-strike['radius']*s,self.y+65*s,strike['radius']*2*s,32*s),width=5*s)
            # Bowtorn arrows / hostile projectiles.
            for p in self.enemy_projectiles:
                sx=self.x+(p[0]-cam)*s; sy=self.y+p[1]*s
                p_kind=p[6] if len(p)>6 else 'arrow'
                if p_kind in ('ball','homing_orb'):
                    radius=(p[8] if len(p)>8 else 13)*s
                    Color(.18,.88,1,.95) if p_kind=='ball' else Color(.82,.25,1,.98)
                    Ellipse(pos=(sx-radius,sy-radius),size=(radius*2,radius*2))
                    Color(.85,.98,1,.8); Line(circle=(sx,sy,radius*1.45),width=1.5*s)
                elif p_kind=='rock':
                    Color(.48,.40,.34,1); Ellipse(pos=(sx-9*s,sy-10*s),size=(18*s,20*s))
                    Color(.82,.60,.38,1); Line(points=[sx-5*s,sy+5*s,sx+3*s,sy+9*s],width=1.5*s)
                else:
                    Color(.78,.68,.48,1); Line(points=[sx-p[2]*.018*s,sy-p[3]*.018*s,sx+p[2]*.018*s,sy+p[3]*.018*s],width=2.5*s)
            # projectiles
            for p in self.projectiles:
                Color(.88,.68,.32,1); ax=p[2]; ay=p[3]; ad=length(ax,ay) or 1; ex=self.x+(p[0]-cam)*s; ey=self.y+p[1]*s; Line(points=[ex-ax/ad*10*s,ey-ay/ad*10*s,ex+ax/ad*10*s,ey+ay/ad*10*s],width=3*s); Line(points=[ex+ax/ad*10*s,ey+ay/ad*10*s,ex+ax/ad*3*s-ay/ad*5*s,ey+ay/ad*3*s+ax/ad*5*s],width=2*s); Line(points=[ex+ax/ad*10*s,ey+ay/ad*10*s,ex+ax/ad*3*s+ay/ad*5*s,ey+ay/ad*3*s-ax/ad*5*s],width=2*s)
            # player
            px=self.x+(self.px-cam)*s; py=self.y+self.py*s
            if self.invuln<=0 or int(self.invuln*18)%2==0:
                Color(.78,.70,.48,1); RoundedRectangle(pos=(px-15*s,py),size=(30*s,49*s),radius=[6*s])
                Color(.91,.42,.18,1); Ellipse(pos=(px-12*s,py+43*s),size=(24*s,22*s))
                ax,ay=self.aim; d=length(ax,ay) or 1
                Color(.95,.85,.66,1); Line(points=[px,py+30*s,px+ax/d*42*s,py+30*s+ay/d*42*s],width=3*s)
                sx=px+ax/d*22*s; sy=py+30*s+ay/d*18*s
                if self.weapon=='sword':
                    Color(.58,.62,.62,1); Line(points=[sx,sy,sx+ax/d*31*s-ay/d*5*s,sy+ay/d*31*s+ax/d*5*s],width=4*s)
                    Color(.72,.49,.25,1); Line(points=[sx-ay/d*7*s,sy+ax/d*7*s,sx+ay/d*7*s,sy-ax/d*7*s],width=3*s)
                else:
                    # Minimal bow silhouette for compatibility with mobile GL drivers.
                    bx=sx+ax/d*17*s; by=sy+ay/d*17*s
                    pxp,pyp=-ay/d,ax/d
                    Color(.22,.10,.045,1)
                    Line(points=[bx+pxp*25*s,by+pyp*25*s,bx+ax/d*3*s,by+ay/d*3*s,bx-pxp*25*s,by-pyp*25*s],width=5*s)
                    Color(.82,.66,.40,1)
                    Line(points=[bx+pxp*25*s,by+pyp*25*s,bx-ax/d*5*s,by-ay/d*5*s,bx-pxp*25*s,by-pyp*25*s],width=1.2*s)
                    Color(.72,.64,.45,1)
                    Line(points=[bx-ax/d*5*s,by-ay/d*5*s,bx+ax/d*34*s,by+ay/d*34*s],width=2*s)
                if self.swing_t>0:
                    Color(.95,.77,.39,.82); pts=[]; base=math.atan2(ay,ax)
                    for j in range(9):
                        aa=base-.85+j*(1.7/8); pts.extend([px+math.cos(aa)*78*s,py+30*s+math.sin(aa)*78*s])
                    Line(points=pts,width=3*s)
            if self.in_shop:
                # A separate walkable safe-room scene, not a frozen combat overlay.
                Color(.012,.020,.022,1); Rectangle(pos=self.pos,size=self.size)
                Color(.075,.085,.075,1); Rectangle(pos=(self.x,self.y+self.height*.34),size=(self.width,self.height*.66))
                Color(.095,.065,.045,1); Rectangle(pos=(self.x,self.y),size=(self.width,self.height*.34))
                Color(.30,.22,.13,1); Line(points=[self.x,self.y+self.height*.34,self.right,self.y+self.height*.34],width=3*s)
                # Stone pillars and warm ceiling lamps.
                for lx in (.08,.30,.70,.92):
                    xx=self.x+self.width*lx
                    Color(.20,.17,.12,1); Rectangle(pos=(xx-13*s,self.y+self.height*.34),size=(26*s,self.height*.48))
                    Color(.95,.52,.16,.16); Ellipse(pos=(xx-42*s,self.y+self.height*.72-42*s),size=(84*s,84*s))
                    Color(.95,.62,.25,1); Ellipse(pos=(xx-7*s,self.y+self.height*.72-7*s),size=(14*s,14*s))
                # Merchant counter and stocked shelves.
                Color(.24,.14,.075,1); RoundedRectangle(pos=(self.x+self.width*.60,self.y+self.height*.34),size=(self.width*.28,self.height*.17),radius=[7*s])
                Color(.66,.43,.20,1); Line(rectangle=(self.x+self.width*.60,self.y+self.height*.34,self.width*.28,self.height*.17),width=2*s)
                for row in range(2):
                    yy=self.y+self.height*(.56+row*.12)
                    Color(.25,.19,.12,1); Rectangle(pos=(self.x+self.width*.62,yy),size=(self.width*.24,5*s))
                    for j in range(5):
                        xx=self.x+self.width*(.64+j*.043)
                        Color(.45+.04*(j%2),.25+.04*row,.10,1); RoundedRectangle(pos=(xx,yy+5*s),size=(12*s,22*s),radius=[2*s])
                # Merchant: hood, robe and lantern at the counter.
                mx=self.x+self.width*.73; my=self.y+self.height*.34
                Color(.18,.13,.09,1); Ellipse(pos=(mx-22*s,my+45*s),size=(44*s,48*s))
                Color(.34,.24,.14,1); RoundedRectangle(pos=(mx-29*s,my),size=(58*s,55*s),radius=[9*s])
                Color(.08,.07,.06,1); Ellipse(pos=(mx-18*s,my+54*s),size=(36*s,31*s))
                Color(.92,.52,.16,1); Ellipse(pos=(mx+34*s,my+26*s),size=(16*s,22*s))
                Color(.95,.55,.18,.18); Ellipse(pos=(mx+22*s,my+12*s),size=(44*s,48*s))
                # Player remains visible and can walk around this safe room.
                ppx=self.x+(self.px-self.camera)*s; ppy=self.y+self.py*s
                Color(.78,.70,.48,1); RoundedRectangle(pos=(ppx-15*s,ppy),size=(30*s,49*s),radius=[6*s])
                Color(.91,.42,.18,1); Ellipse(pos=(ppx-12*s,ppy+43*s),size=(24*s,22*s))
            if self.final_shop_battle:
                # Final boss arena: the familiar merchant shop, wrecked and burning.
                Color(.012,.012,.018,1); Rectangle(pos=self.pos,size=self.size)
                Color(.075,.055,.048,1); Rectangle(pos=(self.x,self.y+self.height*.34),size=(self.width,self.height*.66))
                Color(.16,.095,.055,1); Rectangle(pos=(self.x,self.y),size=(self.width,self.height*.34))
                Color(.34,.20,.12,1); Line(points=[self.x,self.y+self.height*.34,self.right,self.y+self.height*.34],width=4*s)
                # Cracked back wall and torn roof beams.
                for i in range(7):
                    xx=self.x+i*self.width/6
                    Color(.24,.16,.12,.9); Line(points=[xx,self.y+self.height*.37,xx+random.uniform(-22,22)*s,self.top-70*s],width=5*s)
                Color(.30,.16,.10,1); Line(points=[self.x+self.width*.05,self.top-85*s,self.x+self.width*.36,self.top-42*s,self.x+self.width*.58,self.top-105*s],width=11*s)
                Color(.25,.13,.09,1); Line(points=[self.x+self.width*.55,self.top-40*s,self.x+self.width*.82,self.top-110*s,self.right,self.top-70*s],width=9*s)
                # Broken shelves, scattered stock and debris.
                for xx,yy,ww,hh in ((.10,.48,.18,.025),(.37,.58,.16,.022),(.78,.48,.17,.025)):
                    Color(.28,.16,.09,1); Rectangle(pos=(self.x+self.width*xx,self.y+self.height*yy),size=(self.width*ww,self.height*hh))
                    Color(.12,.075,.05,1); Line(points=[self.x+self.width*xx,self.y+self.height*yy,self.x+self.width*(xx+ww),self.y+self.height*(yy+hh*.6)],width=4*s)
                for i in range(18):
                    dx=(i*83+27)%max(1,int(self.width-30*s)); dy=self.y+self.height*(.35+((i*37)%16)/100)
                    Color(.38,.23,.12,.9); RoundedRectangle(pos=(self.x+dx,dy),size=(9*s,5*s),radius=[1*s])
                # The merchant's counter has collapsed into a low hiding place.
                cx=self.x+self.width*.59; cy=self.y+self.height*.34
                Color(.12,.065,.035,1); RoundedRectangle(pos=(cx,cy),size=(self.width*.25,self.height*.14),radius=[4*s])
                Color(.48,.28,.14,1); Line(points=[cx,cy+self.height*.14,cx+self.width*.25,cy+self.height*.14],width=4*s)
                Color(.23,.13,.075,1); Line(points=[cx+self.width*.04,cy,cx+self.width*.10,cy-self.height*.045,cx+self.width*.18,cy],width=6*s)
                # Merchant returns a few seconds into the fight and ducks behind the wrecked counter.
                if self.merchant_returned:
                    mx=cx+self.width*.15; my=cy+self.height*.055
                    Color(.20,.13,.09,1); Ellipse(pos=(mx-16*s,my+8*s),size=(32*s,31*s))
                    Color(.37,.25,.14,1); Ellipse(pos=(mx-13*s,my+13*s),size=(26*s,25*s))
                    Color(.055,.045,.04,1); Ellipse(pos=(mx-11*s,my+19*s),size=(22*s,17*s))
                    Color(.96,.72,.36,1); Ellipse(pos=(mx-7*s,my+24*s),size=(4*s,4*s)); Ellipse(pos=(mx+3*s,my+24*s),size=(4*s,4*s))
                    Color(.24,.16,.10,1); RoundedRectangle(pos=(mx-23*s,my-10*s),size=(46*s,19*s),radius=[5*s])
                # Repaint the boss and player above the destroyed-room backdrop.
                for e in self.enemies:
                    if e['kind']!='boss': continue
                    bx=self.x+(e['x']-cam)*s; by=self.y+e['y']*s
                    if e['flash']>0: Color(1,.55,.35,1)
                    else: Color(.055,.018,.065,1)
                    RoundedRectangle(pos=(bx-52*s,by),size=(104*s,132*s),radius=[12*s])
                    Color(.13,.035,.16,1); Ellipse(pos=(bx-55*s,by+91*s),size=(110*s,58*s))
                    Color(.24,.07,.28,1); Line(points=[bx-34*s,by+112*s,bx-68*s,by+159*s,bx-18*s,by+137*s],width=11*s)
                    Line(points=[bx+34*s,by+112*s,bx+68*s,by+159*s,bx+18*s,by+137*s],width=11*s)
                    Color(.98,.10,.32,1); Ellipse(pos=(bx-25*s,by+78*s),size=(15*s,15*s)); Ellipse(pos=(bx+10*s,by+78*s),size=(15*s,15*s))
                    Color(.35,.10,.40,1); Line(points=[bx-38*s,by+46*s,bx-55*s,by+5*s,bx-20*s,by+19*s],width=7*s)
                    Line(points=[bx+38*s,by+46*s,bx+55*s,by+5*s,bx+20*s,by+19*s],width=7*s)
                # Hostile bolts stay visible in front of the destroyed backdrop.
                for shot in self.enemy_projectiles:
                    qx=self.x+(shot[0]-cam)*s; qy=self.y+shot[1]*s
                    Color(.95,.20,.32,1); Ellipse(pos=(qx-6*s,qy-6*s),size=(12*s,12*s))
                    Color(1,.35,.42,.35); Ellipse(pos=(qx-13*s,qy-13*s),size=(26*s,26*s))
                ppx=self.x+(self.px-cam)*s; ppy=self.y+self.py*s
                if self.invuln<=0 or int(self.invuln*18)%2==0:
                    Color(.78,.70,.48,1); RoundedRectangle(pos=(ppx-15*s,ppy),size=(30*s,49*s),radius=[6*s])
                    Color(.91,.42,.18,1); Ellipse(pos=(ppx-12*s,ppy+43*s),size=(24*s,22*s))
                    ax,ay=self.aim; ad=length(ax,ay) or 1
                    Color(.95,.85,.66,1); Line(points=[ppx,ppy+30*s,ppx+ax/ad*42*s,ppy+30*s+ay/ad*42*s],width=3*s)
                    if self.weapon=='sword':
                        Color(.62,.67,.70,1); Line(points=[ppx+ax/ad*13*s,ppy+29*s,ppx+ax/ad*51*s,ppy+29*s+ay/ad*25*s],width=4*s)
                    else:
                        Color(.62,.34,.13,1); Line(points=[ppx+ax/ad*18*s-ay/ad*17*s,ppy+29*s+ay/ad*18*s+ax/ad*17*s,ppx+ax/ad*18*s+ay/ad*17*s,ppy+29*s+ay/ad*18*s-ax/ad*17*s],width=4*s)
                final_boss=next((e for e in self.enemies if e['kind']=='boss' and (e.get('final_boss') or self.level<150)),None)
                if final_boss:
                    bar_w=self.width*.50; bar_x=self.x+(self.width-bar_w)*.5; bar_y=self.top-91*s
                    Color(.035,.012,.025,.94); RoundedRectangle(pos=(bar_x,bar_y),size=(bar_w,14*s),radius=[5*s])
                    Color(.78,.06,.24,1); RoundedRectangle(pos=(bar_x+2*s,bar_y+2*s),size=((bar_w-4*s)*max(0,final_boss['hp']/final_boss['max']),10*s),radius=[4*s])
                    Color(.95,.72,.78,1); Line(rectangle=(bar_x,bar_y,bar_w,14*s),width=1.2*s)
            # The second LAN player is rendered as a distinct world actor.
            # Position is supplied by the host snapshot (client) or host-side
            # movement simulation (host); it is deliberately not a UI-only marker.
            remote = getattr(self, 'remote_player', None)
            if isinstance(remote, dict) and 'x' in remote and 'y' in remote:
                rx=self.x+(float(remote.get('x',0))-cam)*s
                ry=self.y+float(remote.get('y',72))*s
                rface=1 if float(remote.get('facing',1))>=0 else -1
                Color(.24,.62,.94,1)
                RoundedRectangle(pos=(rx-15*s,ry),size=(30*s,49*s),radius=[6*s])
                Color(.55,.82,1,1); Ellipse(pos=(rx-12*s,ry+43*s),size=(24*s,22*s))
                Color(.85,.94,1,1)
                Line(points=[rx,ry+30*s,rx+rface*35*s,ry+30*s],width=3*s)
                if remote.get('weapon')=='bow':
                    Color(.45,.28,.14,1)
                    Line(points=[rx+rface*18*s,ry+15*s,rx+rface*28*s,ry+30*s,rx+rface*18*s,ry+45*s],width=3*s)
                else:
                    Color(.72,.80,.86,1)
                    Line(points=[rx+rface*12*s,ry+25*s,rx+rface*42*s,ry+43*s],width=4*s)
                if remote.get('hp') is not None:
                    rhp=max(0,min(1,float(remote.get('hp',100))/100.0))
                    Color(.06,.025,.025,1); Rectangle(pos=(rx-18*s,ry+56*s),size=(36*s,4*s))
                    Color(.22,.78,.95,1); Rectangle(pos=(rx-18*s,ry+56*s),size=(36*s*rhp,4*s))
            # Companions use the player's silhouette at a smaller scale, with
            # role-specific weapons and colors so they read clearly at a glance.
            for ally in self.companions:
                ax=self.x+(ally['x']-cam)*s; ay=self.y+ally['y']*s
                k=.62
                Color(.30,.66,.76,1) if ally['kind']=='archer' else Color(.78,.62,.34,1)
                RoundedRectangle(pos=(ax-15*k*s,ay),size=(30*k*s,49*k*s),radius=[5*k*s])
                Color(.91,.42,.18,1); Ellipse(pos=(ax-12*k*s,ay+43*k*s),size=(24*k*s,22*k*s))
                hp_ratio=max(0,ally.get('hp',48))/max(1,ally.get('max_hp',48))
                Color(.035,.025,.02,.9); RoundedRectangle(pos=(ax-17*k*s,ay+51*k*s),size=(34*k*s,4*k*s),radius=[2*k*s])
                Color(.18,.82,.32,1) if hp_ratio>.35 else Color(.92,.20,.12,1)
                RoundedRectangle(pos=(ax-16*k*s,ay+52*k*s),size=(32*k*s*hp_ratio,2*k*s),radius=[1*k*s])
                if ally['kind']=='archer':
                    # Bow + string + small quiver.
                    Color(.48,.27,.12,1)
                    Line(points=[ax+9*k*s,ay+15*k*s,ax+21*k*s,ay+30*k*s,ax+9*k*s,ay+45*k*s],width=2.2*k*s)
                    Color(.88,.82,.68,1); Line(points=[ax+9*k*s,ay+15*k*s,ax+9*k*s,ay+45*k*s],width=1*k*s)
                    Color(.35,.22,.12,1); Line(points=[ax-12*k*s,ay+24*k*s,ax-19*k*s,ay+42*k*s],width=3*k*s)
                else:
                    # Sword, guard and hilt.
                    Color(.72,.78,.82,1); Line(points=[ax+9*k*s,ay+25*k*s,ax+27*k*s,ay+43*k*s],width=3.5*k*s)
                    Color(.48,.28,.13,1); Line(points=[ax+7*k*s,ay+30*k*s,ax+15*k*s,ay+22*k*s],width=2.5*k*s)
                    Color(.82,.66,.40,1); Line(points=[ax+7*k*s,ay+27*k*s,ax+11*k*s,ay+31*k*s],width=2*k*s)
                    # Brief sword-swing arc, matching the player's melee feedback.
                    if ally.get('swing_t',0)>0:
                        direction=ally.get('swing_dir',1)
                        fade=min(1.0,ally['swing_t']/.20)
                        Color(1.0,.82,.48,.78*fade)
                        arc_pts=[]
                        base=0 if direction>0 else math.pi
                        for j in range(7):
                            aa=base-.72+j*(1.44/6)
                            arc_pts.extend([ax+math.cos(aa)*49*k*s,
                                            ay+27*k*s+math.sin(aa)*49*k*s])
                        Line(points=arc_pts,width=2.4*k*s)
                        Color(.86,.91,.94,.9*fade)
                        hand_x=ax+direction*8*k*s; hand_y=ay+28*k*s
                        Line(points=[hand_x,hand_y,
                                     hand_x+direction*30*k*s,hand_y+18*k*s],
                             width=3*k*s)
            # HUD top
            Color(.015,.018,.02,.88); Rectangle(pos=(self.x,self.top-64*s),size=(self.width,64*s))
            hp_x=self.x+28*s; hp_y=self.top-48*s; hp_w=220*s; hp_h=18*s
            Color(.12,.025,.025,1); RoundedRectangle(pos=(hp_x,hp_y),size=(hp_w,hp_h),radius=[6*s])
            hp_color=(.18,.78,.34,1) if self.health>55 else ((.95,.62,.16,1) if self.health>25 else (.92,.16,.12,1))
            Color(*hp_color); RoundedRectangle(pos=(hp_x+3*s,hp_y+3*s),size=(max(0,(hp_w-6*s)*self.health/max(1,self.max_health)),hp_h-6*s),radius=[4*s])
            Color(.88,.82,.68,1); Line(rectangle=(hp_x,hp_y,hp_w,hp_h),width=1.7*s)
            if self.health<30:
                Color(.95,.12,.08,.18+.12*math.sin(self.world_time*7)); Line(rectangle=(hp_x-3*s,hp_y-3*s,hp_w+6*s,hp_h+6*s),width=2*s)
            # Original scrap meter beside HP: fill tracks the real resource value.
            scrap_x=hp_x+hp_w+22*s; scrap_y=hp_y+hp_h*.5
            scrap_w=112*s; scrap_h=34*s; scrap_value=max(0,min(300,int(self.scrap)))
            Color(.035,.028,.022,.96); RoundedRectangle(pos=(scrap_x,scrap_y-scrap_h*.5),size=(scrap_w,scrap_h),radius=[7*s])
            Color(.20,.13,.065,1); RoundedRectangle(pos=(scrap_x+5*s,scrap_y-10*s),size=(scrap_w-10*s,20*s),radius=[3*s])
            fill_w=(scrap_w-10*s)*(scrap_value/300.0)
            if fill_w>0:
                Color(.88,.52,.16,1); RoundedRectangle(pos=(scrap_x+5*s,scrap_y-10*s),size=(fill_w,20*s),radius=[3*s])
            Color(.78,.55,.23,1); Line(rounded_rectangle=(scrap_x,scrap_y-scrap_h*.5,scrap_w,scrap_h,7*s),width=1.5*s)
        # labels are managed in root
    def on_size(self,*_):self.draw_scene()


class GearWidget(Widget):
    def __init__(self,speed=28,**kw):
        super().__init__(**kw); self.angle=0.0; self.speed=speed
        Clock.schedule_interval(self.tick,1/24); self.bind(pos=self.draw,size=self.draw); self.draw()
    def tick(self,dt):
        if self.opacity <= 0:
            return
        self.angle=(self.angle+self.speed*dt)%360; self.draw()
    def draw(self,*_):
        self.canvas.clear(); cx,cy=self.center; r=min(self.size)*.43
        with self.canvas:
            PushMatrix(); Rotate(angle=self.angle,origin=(cx,cy))
            Color(.40,.34,.23,.95); Line(circle=(cx,cy,r),width=max(3,r*.12))
            Color(.68,.55,.34,.95)
            for i in range(12):
                a=math.radians(i*30); x1=cx+math.cos(a)*r*.78; y1=cy+math.sin(a)*r*.78
                x2=cx+math.cos(a)*r*1.10; y2=cy+math.sin(a)*r*1.10
                Line(points=[x1,y1,x2,y2],width=max(4,r*.15))
            Color(.12,.13,.12,1); Ellipse(pos=(cx-r*.28,cy-r*.28),size=(r*.56,r*.56))
            Color(.82,.68,.43,1); Line(circle=(cx,cy,r*.26),width=max(2,r*.07))
            PopMatrix()


class AshfallRoot(FloatLayout):
    def __init__(self,save_path=None,**kw):
        super().__init__(**kw); self.base_save_path=save_path or os.path.join(os.getcwd(),'ashfall_progress.json'); self.storage_notice=''
        app=App.get_running_app(); audio_dir=getattr(app,'user_data_dir',os.path.dirname(self.base_save_path)) if app else os.path.dirname(self.base_save_path)
        self.audio=GameAudio(audio_dir); self.audio.play_music()
        self.slot_paths=[os.path.join(os.path.dirname(self.base_save_path),f'ashfall_slot_{i}.json') for i in range(1,16)]
        self.selected_slot=1; self.slot_action='continue'; self.menu_screen='main'
        # Import saves from older ASHFALL releases without deleting the originals.
        self._import_legacy_save_files(self.slot_paths)
        self.game=GameView(save_path=self.slot_paths[0],size_hint=(1,1)); self.add_widget(self.game)
        self.game.save_enabled=False
        self.menu_active=True; self.settings_open=False; self._was_in_shop=False; self._last_menu_screen=None
        self.controls_layout_path=os.path.join(os.path.dirname(os.path.abspath(self.base_save_path)),'ashfall_controls_layout.json')
        self.controls_layout={}; self.controls_edit_mode=False; self._layout_drag_uid=None; self._layout_drag_button=None; self._layout_drag_offset=(0,0)
        self._load_controls_layout()
        self.room_service=LocalRoomService(self.show_found_rooms,self.set_room_status); self.network_match_started=False; self.local_nick='PLAYER'; self.room_buttons=[]; self.room_status='Choose a network action.'; self.room_mode='campaign'; self._net_tick=0.0; self.remote_player=None
        # Stage 2 controls: discrete movement buttons on the left,
        # combat / healing / dash grouped at the right-center.
        self.left=VirtualStick(tint=(.8,.78,.67,.95))
        self.left.opacity=1
        self.add_widget(self.left)
        self.move_left=GameActionButton('←',lambda v:self.set_direction(-1,v),(.22,.25,.24,.96),hold=True)
        self.move_right=GameActionButton('→',lambda v:self.set_direction(1,v),(.22,.25,.24,.96),hold=True)
        self.jump=GameActionButton('JUMP',self.set_jump,(.35,.32,.20,.96),hold=True,icon_only=True)
        self.aim=VirtualStick(tint=(.25,.72,1,.98))
        self.add_widget(self.aim)
        self.buttons=[]
        self.fire=GameActionButton('BOW',self.set_fire,(.55,.16,.12,.94),hold=True,icon_only=True)
        self.hit=GameActionButton('ATTACK',self.set_hit,(.48,.34,.16,.95),hold=True,icon_only=True)
        self.dash=GameActionButton('DASH',self.game.dash,(.16,.43,.28,.96),icon_only=True)
        self.med=GameActionButton('HEAL',self.game.use_med,(.42,.34,.16,.96),icon_only=True)
        self.auto_btn=GameActionButton('AUTO',self.toggle_auto_attack,(.25,.25,.23,.96),icon_only=True)
        for b in (self.move_left,self.move_right,self.jump,self.fire,self.hit,self.dash,self.med,self.auto_btn):
            self.add_widget(b);self.buttons.append(b)
        self.direction_buttons={-1:False,1:False}; self.last_aim_input=None
        self.swap_btn=GameActionButton('SWAP',self.swap_weapon,(.34,.29,.19,.97),icon_only=True)
        self.add_widget(self.swap_btn)
        self.shop_category='weapons'
        self.shop_category_buttons=[]
        for caption,category in [('WEAPONS','weapons'),('ABILITIES','abilities'),('HEALTH','health'),('COMPANIONS','companions')]:
            b=GameActionButton(caption,lambda c=category:self.set_shop_category(c),(.25,.29,.25,.98))
            self.add_widget(b); self.shop_category_buttons.append(b)
        self.shop_buttons=[]
        shop_defs=[
            ('SWORD DAMAGE +1  ·  24','sword','weapons','S'),('BOW DAMAGE +1  ·  30','bow','weapons','B'),
            ('DASH POWER +1  ·  14','dash','abilities','D'),('SUPER CHARGE  ·  24','supercharge','abilities','×5'),
            ('BANDAGE +1  ·  6','bandage','abilities','+'),('ARROWS +24  ·  4','ammo','abilities','A'),
            ('AUTO ATTACK  ·  300','auto_attack','abilities','AUTO'),
            ('MAX HP +20  ·  18','max_hp','health','HP'),('ARMOR +1  ·  20','armor','health','R'),
            ('REST  ·  FREE','rest','health','H'),('RECRUIT COMPANION  ·  50','companion','companions','C'),
            ('UPGRADE COMPANIONS','companion_upgrade','companions','+')]
        shop_icon_map={'sword':'sword','bow':'bow','dash':'dash','supercharge':'super',
            'bandage':'medkit','ammo':'ammo','auto_attack':'auto','max_hp':'max_health',
            'armor':'armor','rest':'health','companion':'swordsman','companion_upgrade':'archer'}
        for caption,item,category,ico in shop_defs:
            b=SandboxToolButton(caption,lambda it=item:self.game.shop_buy(it),(.30,.25,.16,.98))
            b.icon_kind=shop_icon_map[item]
            b.draw_tool()
            b.shop_item=item; b.shop_category=category
            self.add_widget(b); self.shop_buttons.append(b)
        self.shop_nav_buttons=[]
        for caption,callback in [('NEXT LEVEL',self.game.leave_shop),('EXIT TO MENU',self.exit_shop_to_menu)]:
            b=GameActionButton(caption,callback,(.24,.31,.25,.99)); self.add_widget(b); self.shop_nav_buttons.append(b)
        self.shop_title=Label(text='',markup=True,halign='center',valign='middle',size_hint=(None,None))
        self.add_widget(self.shop_title)
        self.objective=Label(text='',markup=True,halign='right',valign='top',size_hint=(None,None),color=(.92,.84,.65,1))
        self.add_widget(self.objective)
        self.hud=Label(text='',markup=True,halign='left',valign='middle',size_hint=(None,None));self.add_widget(self.hud)
        self.notice=Label(text='',markup=True,halign='center',valign='middle',size_hint=(None,None));self.add_widget(self.notice)
        self.restart=GameActionButton('RESTART',self.restart_game,(.35,.12,.12,.97));self.add_widget(self.restart)
        # Restart is only shown after death or victory, never on menu screens.
        self.restart.opacity=0; self.restart.disabled=True
        self.pause_btn=GameActionButton('MENU',self.open_menu,(.18,.22,.20,.96)); self.add_widget(self.pause_btn)
        self.bestiary_btn=GameActionButton('BESTIARY',self.toggle_bestiary,(.24,.31,.25,.96),menu_style=True); self.add_widget(self.bestiary_btn)
        self.bestiary_panel=Label(text='',markup=True,color=(1,.94,.82,1),halign='left',valign='top',
                                  size_hint=(None,None),padding=(14,12))
        self.add_widget(self.bestiary_panel); self.bestiary_panel.opacity=0
        self.bestiary_close=GameActionButton('CLOSE',self.toggle_bestiary,(.30,.25,.16,.98),menu_style=True)
        self.add_widget(self.bestiary_close); self.bestiary_close.opacity=0; self.bestiary_close.disabled=True

        # Main menu: rotating gears on the left, navigation on the right.
        self.menu_title=Label(text='ASHFALL',bold=True,color=(.93,.79,.53,1),font_size='42sp',halign='left',valign='middle',size_hint=(None,None)); self.add_widget(self.menu_title)
        self.menu_subtitle=Label(text='THE LAST CHAMBER',bold=True,color=(.72,.68,.59,1),font_size='16sp',halign='left',valign='middle',size_hint=(None,None)); self.add_widget(self.menu_subtitle)
        self.gears=[GearWidget(size_hint=(None,None)),GearWidget(size_hint=(None,None),speed=-18)]
        for gear in self.gears:self.add_widget(gear)
        self.menu_buttons=[]
        for caption,callback in [('PLAY',self.show_continue_slots),('NEW GAME',self.show_new_slots),('SOLO SANDBOX',self.start_sandbox),('BESTIARY',self.open_bestiary),('LOCAL MULTIPLAYER',self.show_network_menu),('SETTINGS',self.open_settings),('EXIT',self.exit_game)]:
            b=GameActionButton(caption,callback,(.20,.24,.21,.98),menu_style=True); self.add_widget(b); self.menu_buttons.append(b)
        self.bestiary_title=Label(text='THE FIELD GUIDE',bold=True,color=(.93,.79,.53,1),halign='center',valign='middle',size_hint=(None,None)); self.add_widget(self.bestiary_title)
        self.bestiary_info=Label(text='',markup=True,color=(1,.94,.82,1),halign='center',valign='middle',size_hint=(None,None)); self.add_widget(self.bestiary_info)
        self.bestiary_model=CreatureModelPreview(size_hint=(None,None)); self.add_widget(self.bestiary_model); self.bestiary_model.opacity=0
        self.bestiary_back=GameActionButton('BACK TO MENU',self.show_main_menu,(.30,.25,.16,.98),menu_style=True); self.add_widget(self.bestiary_back)
        self.bestiary_book_back=GameActionButton('BACK TO BOOK',self.show_bestiary_book,(.30,.25,.16,.98),menu_style=True); self.add_widget(self.bestiary_book_back)
        self.bestiary_portraits=[]
        # Build the book from the exact species catalog used by campaign levels.
        # Every generated species appears once, grouped by its actual region.
        self.bestiary_data=[]
        for region_index in range(15):
            roster=[]
            for level_no in range(region_index*10+1, region_index*10+11):
                if 1 <= level_no <= len(GameView.LEVEL_ENEMY_ROSTERS):
                    for species in GameView.LEVEL_ENEMY_ROSTERS[level_no-1]:
                        if species not in roster: roster.append(species)
            for species in roster:
                archetype,hp,speed,damage,palette=GameView.REGION_ENEMY_DATA[species]
                self.bestiary_data.append((species,'◆',species.replace('_',' ').upper(),
                    'First encountered in %s. %s behaviour.'%(GameView.REGION_NAMES[region_index],archetype),region_index))
            # One regional-boss entry per region; paired level encounters add to its counter.
            boss_key='boss_region_%02d'%region_index
            boss_name=GameView.REGION_BOSSES[region_index].title()
            self.bestiary_data.append((boss_key,'♛',boss_name,
                'Regional boss of %s. Has an enraged second phase.'%GameView.REGION_NAMES[region_index],region_index))
            if region_index==14:
                self.bestiary_data.append(('boss_level_150_A','♛','Fortress Guardian',
                    'Final champion of the Cursed Fortress.',region_index))
                self.bestiary_data.append(('boss_level_150_B','♛','Fortress Regent',
                    'Final ruler of the Cursed Fortress.',region_index))
        self.bestiary_region=0
        self.bestiary_page=0
        self.bestiary_prev=GameActionButton('PREVIOUS',self.bestiary_page_prev,(.30,.25,.16,.98),menu_style=True); self.add_widget(self.bestiary_prev); self.bestiary_prev.opacity=0; self.bestiary_prev.disabled=True
        self.bestiary_next=GameActionButton('NEXT',self.bestiary_page_next,(.30,.25,.16,.98),menu_style=True); self.add_widget(self.bestiary_next); self.bestiary_next.opacity=0; self.bestiary_next.disabled=True
        self.bestiary_portraits=[]
        for i in range(12):
            b=EnemyPortraitButton('SEALED',lambda:self.show_bestiary_book(),(.22,.27,.22,.99),'drifter',menu_style=True)
            self.add_widget(b); self.bestiary_portraits.append(b); b.opacity=0; b.disabled=True
        for w in (self.bestiary_title,self.bestiary_info,self.bestiary_back,self.bestiary_book_back): w.opacity=0
        self.bestiary_back.disabled=True; self.bestiary_book_back.disabled=True
        self.settings_label=Label(
            text='CONTROLS\nMove: left joystick\nAim: right joystick\nCombat: sword / bow / dash / heal\nDifficulty changes enemy count, HP and damage.\nHardcore deletes this save after any death.',
            color=(1,.94,.82,1),halign='center',valign='middle',size_hint=(None,None))
        self.add_widget(self.settings_label)
        self.settings_brightness_title=Label(text='MENU BRIGHTNESS',bold=True,color=(1,.86,.61,1),halign='center',valign='middle',size_hint=(None,None))
        self.add_widget(self.settings_brightness_title)
        self.settings_brightness=Slider(min=0,max=100,value=72,step=1,size_hint=(None,None))
        self.settings_brightness.bind(value=self.set_menu_brightness)
        self.add_widget(self.settings_brightness)
        self.settings_brightness_value=Label(text='72%',color=(1,.94,.82,1),halign='center',valign='middle',size_hint=(None,None))
        self.add_widget(self.settings_brightness_value)
        self.settings_back=GameActionButton('BACK',self.close_settings,(.30,.25,.16,.98),menu_style=True); self.add_widget(self.settings_back)
        self.settings_difficulty=GameActionButton('DIFFICULTY: NORMAL',self.cycle_difficulty,(.24,.31,.25,.98),menu_style=True); self.add_widget(self.settings_difficulty)
        self.settings_hardcore=GameActionButton('HARDCORE: OFF',self.toggle_hardcore,(.24,.31,.25,.98),menu_style=True); self.add_widget(self.settings_hardcore)
        self.settings_music=GameActionButton('MUSIC: ON',self.toggle_music,(.24,.31,.25,.98),menu_style=True); self.add_widget(self.settings_music)
        self.settings_sfx=GameActionButton('SOUND: ON',self.toggle_sfx,(.24,.31,.25,.98),menu_style=True); self.add_widget(self.settings_sfx)
        self.settings_edit_controls=GameActionButton('EDIT CONTROL LAYOUT',self.begin_controls_edit,(.24,.36,.28,.98),menu_style=True); self.add_widget(self.settings_edit_controls)
        self.settings_layout_reset=GameActionButton('RESET LAYOUT',self.reset_controls_layout,(.34,.27,.18,.98),menu_style=True); self.add_widget(self.settings_layout_reset); self.settings_layout_reset.opacity=0; self.settings_layout_reset.disabled=True
        self.setup_title=Label(text='NEW SAVE SETTINGS',bold=True,color=(1,.88,.66,1),halign='center',valign='middle',size_hint=(None,None)); self.add_widget(self.setup_title)
        self.setup_difficulty=GameActionButton('DIFFICULTY: NORMAL',self.cycle_setup_difficulty,(.24,.31,.25,.98),menu_style=True); self.add_widget(self.setup_difficulty)
        self.setup_hardcore=GameActionButton('HARDCORE: OFF',self.toggle_setup_hardcore,(.24,.31,.25,.98),menu_style=True); self.add_widget(self.setup_hardcore)
        self.setup_start=GameActionButton('START CAMPAIGN',self.start_new_slot,(.20,.36,.24,.98),menu_style=True); self.add_widget(self.setup_start)
        self.setup_back=GameActionButton('BACK',self.show_new_slots,(.30,.25,.16,.98),menu_style=True); self.add_widget(self.setup_back)
        self._setup_difficulty='normal'; self._setup_hardcore=False; self._hardcore_death_handled=False
        self.slot_title=Label(text='',markup=True,halign='center',valign='middle',size_hint=(None,None)); self.add_widget(self.slot_title)
        self.slot_buttons=[]
        for i in range(15):
            b=GameActionButton('SLOT '+str(i+1),lambda n=i+1:self.choose_slot(n),(.22,.31,.25,.98),menu_style=True)
            self.add_widget(b); self.slot_buttons.append(b)
        self.slot_back=GameActionButton('BACK',self.show_main_menu,(.30,.25,.16,.98),menu_style=True); self.add_widget(self.slot_back)
        self.net_title=Label(text='',markup=True,halign='center',valign='middle',size_hint=(None,None)); self.add_widget(self.net_title)
        self.net_status=Label(text='',markup=True,halign='center',valign='middle',size_hint=(None,None)); self.add_widget(self.net_status)
        self.nick_input=TextInput(text='PLAYER',hint_text='YOUR NICKNAME',multiline=False,size_hint=(None,None),font_size='18sp',foreground_color=(.96,.91,.78,1),background_color=(.08,.10,.09,1),cursor_color=(.9,.75,.4,1),padding=[10,10])
        self.ip_input=TextInput(text='',hint_text='HOST IP  (e.g. 192.168.1.10)',multiline=False,size_hint=(None,None),font_size='18sp',foreground_color=(.98,.94,.84,1),hint_text_color=(.72,.69,.59,1),background_normal='',background_active='',background_color=(.035,.055,.05,1),cursor_color=(.95,.76,.38,1),padding=[12,10])
        # A clearly visible framed input so players can immediately see where to type the host IP.
        with self.ip_input.canvas.before:
            Color(.035,.055,.05,1)
            self.ip_input_bg=RoundedRectangle(pos=self.ip_input.pos,size=self.ip_input.size,radius=[8])
            Color(.78,.59,.30,1)
            self.ip_input_border=Line(rectangle=(self.ip_input.x,self.ip_input.y,self.ip_input.width,self.ip_input.height),width=1.35)
        self.ip_input.bind(pos=self._update_ip_input_frame,size=self._update_ip_input_frame)
        self.add_widget(self.nick_input); self.add_widget(self.ip_input)
        self.join_ip_btn=GameActionButton('JOIN BY IP',self.join_direct_ip,(.25,.34,.25,.98),menu_style=True); self.add_widget(self.join_ip_btn)
        self.net_buttons=[]
        for caption,cb in [('HOST CAMPAIGN',lambda:self.host_room('campaign')),('HOST SANDBOX',lambda:self.host_room('sandbox')),('FIND ROOMS',self.find_rooms),('BACK',self.show_main_menu)]:
            b=GameActionButton(caption,cb,(.22,.31,.25,.98),menu_style=True); self.add_widget(b); self.net_buttons.append(b)
        self.net_back=GameActionButton('BACK TO MULTIPLAYER',self.show_network_menu,(.30,.25,.16,.98),menu_style=True); self.add_widget(self.net_back)
        self.room_search_again=GameActionButton('SEARCH AGAIN',self.find_rooms,(.22,.34,.25,.98),menu_style=True); self.add_widget(self.room_search_again)
        self.player_name_tag=Label(text='',bold=True,color=(1,.91,.66,1),outline_color=(0,0,0,1),outline_width=2,
                                   halign='center',valign='middle',size_hint=(None,None),font_size='13sp')
        self.add_widget(self.player_name_tag); self.player_name_tag.opacity=0
        self.lobby_title=Label(text='',markup=True,halign='center',valign='middle',size_hint=(None,None)); self.add_widget(self.lobby_title)
        self.sandbox_buttons=[]
        self.sandbox_menu_open=False; self.sandbox_tab='WORLD'; self.sandbox_region=0; self.sandbox_monster_region_selected=False; self.sandbox_boss_region_selected=False
        self.sandbox_toggle=GameActionButton('SANDBOX',self.toggle_sandbox_menu,(.18,.27,.22,.98),menu_style=True)
        self.add_widget(self.sandbox_toggle); self.sandbox_buttons.append(self.sandbox_toggle)
        self.sandbox_panel=Widget(); self.add_widget(self.sandbox_panel)
        with self.sandbox_panel.canvas.before:
            Color(.035,.055,.048,.97); self.sandbox_panel_bg=RoundedRectangle(pos=(0,0),size=(1,1),radius=[12])
            Color(.62,.49,.29,1); self.sandbox_panel_border=Line(rounded_rectangle=(0,0,1,1,12),width=1.2)
        self.sandbox_panel.bind(pos=self._draw_sandbox_panel,size=self._draw_sandbox_panel)
        self.sandbox_panel.opacity=0; self.sandbox_panel.disabled=True
        self.sandbox_title=Label(text='SANDBOX TOOLBOX',bold=True,color=(1,.86,.63,1),halign='center',valign='middle',size_hint=(None,None)); self.add_widget(self.sandbox_title)
        self.sandbox_tabs=[]
        for tab in ('MONSTERS','BOSSES','UPGRADES','ALLIES','CRATES','WORLD'):
            b=GameActionButton(tab,lambda t=tab:self.show_sandbox_tab(t),(.20,.31,.25,.98),menu_style=True)
            self.add_widget(b); self.sandbox_tabs.append(b)
        self.sandbox_items=[]; self.sandbox_page=0; self.sandbox_defs=[]
        for i in range(9):
            b=SandboxToolButton('',lambda:None,(.22,.29,.23,.98))
            self.add_widget(b); self.sandbox_items.append(b); b.opacity=0; b.disabled=True
        self.sandbox_prev=GameActionButton('◀',lambda:self.change_sandbox_page(-1),(.26,.31,.25,.98),menu_style=True); self.add_widget(self.sandbox_prev)
        self.sandbox_next=GameActionButton('▶',lambda:self.change_sandbox_page(1),(.26,.31,.25,.98),menu_style=True); self.add_widget(self.sandbox_next)
        self.sandbox_close=GameActionButton('CLOSE',self.toggle_sandbox_menu,(.34,.22,.16,.98),menu_style=True); self.add_widget(self.sandbox_close)
        self.sandbox_exit=GameActionButton('EXIT SANDBOX',self.exit_sandbox,(.34,.22,.16,.98),menu_style=True); self.add_widget(self.sandbox_exit)
        for _w in [self.sandbox_toggle,self.sandbox_title,self.sandbox_close,self.sandbox_exit,self.sandbox_prev,self.sandbox_next]+self.sandbox_tabs+self.sandbox_items:
            _w.opacity=0; _w.disabled=True
        self._sandbox_item_defs=[]
        # Keep the entire sandbox toolbox detached from the widget tree while
        # the player is in the main menu/campaign. Invisible overlay widgets
        # must never sit above the primary menu's touch targets on Android.
        self._sandbox_widgets=[self.sandbox_panel,self.sandbox_toggle,self.sandbox_title,
            self.sandbox_close,self.sandbox_exit,self.sandbox_prev,self.sandbox_next,
            *self.sandbox_tabs,*self.sandbox_items]
        for _sandbox_widget in self._sandbox_widgets:
            if _sandbox_widget.parent is self:
                self.remove_widget(_sandbox_widget)
        self.menu_shade=Widget(); self.add_widget(self.menu_shade)
        # Shade is drawn by its canvas and stays above the game but below menu widgets.
        with self.menu_shade.canvas:
            self.menu_shade_color=Color(0,0,0,1); self.menu_shade_rect=Rectangle(pos=self.pos,size=self.size)
        self.menu_shade.bind(pos=lambda *_:setattr(self.menu_shade_rect,'pos',self.menu_shade.pos),size=lambda *_:setattr(self.menu_shade_rect,'size',self.menu_shade.size))
        # Keep the shade above the game canvas but below every menu/control widget.
        # Kivy uses index 0 for the front of the child stack; a fixed index (11)
        # can place the opaque shade in front of the menu and make the whole app
        # look like a blank black screen. The game is the bottom-most child.
        self.remove_widget(self.menu_shade)
        self.add_widget(self.menu_shade, index=max(0, len(self.children)-1))
        Clock.schedule_interval(self.sync,1/30); self.bind(size=self.layout_controls,pos=self.layout_controls); self.layout_controls()
        self.set_menu_brightness(self.settings_brightness, self.settings_brightness.value)
        self.open_menu()
    def _hide_bestiary_screen(self):
        for w in [getattr(self,'bestiary_title',None),getattr(self,'bestiary_info',None),getattr(self,'bestiary_back',None),getattr(self,'bestiary_book_back',None),getattr(self,'bestiary_model',None),getattr(self,'bestiary_prev',None),getattr(self,'bestiary_next',None)]+list(getattr(self,'bestiary_portraits',[])):
            if w is not None:
                if hasattr(w,'reset_touch'): w.reset_touch()
                w.opacity=0
                if isinstance(w,GameActionButton): w.disabled=True

    def open_bestiary(self):
        self.menu_screen='bestiary'; self.settings_open=False
        self.bestiary_region=self.game.region_index()
        self._hide_subscreens()
        for b in self.menu_buttons: b.opacity=0; b.disabled=True
        self.menu_title.opacity=0; self.menu_subtitle.opacity=0
        self._hide_bestiary_screen()
        self.show_bestiary_book()

    def _refresh_bestiary_page(self):
        region=max(0,min(14,int(getattr(self,'bestiary_region',0))))
        self.bestiary_region=region
        seen=self.game.bestiary_seen
        entries=[entry for entry in self.bestiary_data if entry[4]==region and entry[0] in seen]
        for i,button in enumerate(self.bestiary_portraits):
            if i < len(entries):
                kind,glyph,name,desc,_region=entries[i]
                count=max(0,int(self.game.bestiary_counts.get(kind,0)))
                short_name=name[:17]
                button.caption='%s  x%d'%(short_name,count); button.lbl.text=button.caption
                button.creature_kind=kind; button.creature_model.set_kind('mini_boss' if kind.startswith('boss_') else kind)
                if hasattr(button.creature_model,'set_region'):
                    button.creature_model.set_region(region if kind.startswith('boss_') else None)
                button.callback=lambda k=kind:self.show_bestiary_dossier(k)
                button.opacity=1; button.disabled=False
            else:
                button.opacity=0; button.disabled=True
        discovered=len(entries)
        self.bestiary_title.text='LOCATION %02d/15  |  %s  |  %d DISCOVERED'%(region+1,GameView.REGION_NAMES[region],discovered)
        self.bestiary_info.text=('Select a discovered creature to inspect it.' if discovered else
            'No creatures discovered in this location yet. Defeat enemies here to reveal them.')
        self.bestiary_info.opacity=1
        self.bestiary_prev.opacity=1; self.bestiary_prev.disabled=region<=0
        self.bestiary_next.opacity=1; self.bestiary_next.disabled=region>=14
        self.bestiary_prev.caption='PREVIOUS LOCATION'; self.bestiary_prev.lbl.text=self.bestiary_prev.caption
        self.bestiary_next.caption='NEXT LOCATION'; self.bestiary_next.lbl.text=self.bestiary_next.caption
        self.layout_controls()

    def bestiary_page_prev(self):
        self.bestiary_region=max(0,self.bestiary_region-1); self._refresh_bestiary_page()

    def bestiary_page_next(self):
        self.bestiary_region=min(14,self.bestiary_region+1); self._refresh_bestiary_page()

    def show_bestiary_book(self):
        self._hide_bestiary_screen()
        self.bestiary_title.opacity=1
        self.bestiary_back.opacity=1; self.bestiary_back.disabled=False
        self.bestiary_book_back.opacity=0; self.bestiary_book_back.disabled=True
        self._refresh_bestiary_page()

    def show_bestiary_dossier(self,kind):
        self._hide_bestiary_screen()
        entry=next((x for x in self.bestiary_data if x[0]==kind),None)
        if not entry:return
        _,glyph,name,desc,region_index=entry
        if kind not in self.game.bestiary_seen:return
        self.bestiary_model.set_kind('mini_boss' if kind.startswith('boss_') else kind)
        if hasattr(self.bestiary_model,'set_region'):
            self.bestiary_model.set_region(region_index if kind.startswith('boss_') else None)
        self.bestiary_model.opacity=1
        profiles={
            'drifter':(3,62,12),'shiver':(3,132,14),'bowtorn':(4,48,15),
            'deep_drifter':(7,42,21),'nightmare':(6,82,18),'skyrend':(5,88,16),
            'mini_boss':(65,65,20),'boss':(220,105,25),
            'hollow_stalker':(9,78,24),'ember_widow':(8,58,22),
            'pale_oracle':(7,52,18),'rift_beast':(12,46,28),'crownless':(15,64,30)}
        hp,speed,damage=profiles.get(kind,(0,0,0))
        if kind in GameView.REGION_ENEMY_DATA:
            archetype,hp,speed,damage,_=GameView.REGION_ENEMY_DATA[kind]
            profile='[b]FIELD PROFILE[/b]\nVitality: %d HP\nMovement: %d\nAttack damage: %d\nBehaviour: %s'%(hp,speed,damage,archetype)
        elif kind.startswith('boss_'):
            boss_level=150 if kind.startswith('boss_level_150') else (region_index*10+5); final=kind.endswith('_B'); hp=220 if final else (145+((boss_level-1)//10)*24+boss_level*1.35); speed=105 if final else 82+((boss_level-1)//10)*3; damage=25 if final else 19+((boss_level-1)//10)*2
            profile='[b]BOSS PROFILE[/b]\nEncounter level: %d+\nVitality: %d HP\nMovement: %d\nAttack damage: %d\nTwo phases'%(boss_level,int(hp),speed,damage)
        else:
            profile='[b]BASE FIELD PROFILE[/b]\nVitality: %d HP\nMovement: %d\nAttack damage: %d'%(hp,speed,damage)
        if kind not in self.game.bestiary_seen:
            self.bestiary_info.text='[b]%s  %s[/b]\n\n[color=999999]No field observations recorded yet.[/color]\nDefeat this creature to reveal its dossier.\n\n%s'%(glyph,name.upper(),profile)
        else:
            self.bestiary_info.text='[b]%s[/b]\n\n%s\n\n%s\n\n[color=9bd7a7]ENCOUNTERS RECORDED: %d[/color]'%(name.upper(),desc,profile,int(self.game.bestiary_counts.get(kind,0)))
        self.bestiary_title.text=name.upper()
        self.bestiary_title.opacity=1; self.bestiary_info.opacity=1
        self.bestiary_book_back.opacity=1; self.bestiary_book_back.disabled=False
        self.bestiary_back.opacity=1; self.bestiary_back.disabled=False
        self.layout_controls()

    def toggle_bestiary(self):
        # Kept for compatibility with older pause-menu callbacks.
        self.open_bestiary()

    def _update_ip_input_frame(self, *_):
        if hasattr(self, 'ip_input_bg'):
            self.ip_input_bg.pos=self.ip_input.pos; self.ip_input_bg.size=self.ip_input.size
            self.ip_input_border.rectangle=(self.ip_input.x,self.ip_input.y,self.ip_input.width,self.ip_input.height)

    def _hide_subscreens(self):
        if hasattr(self,'bestiary_portraits'): self._hide_bestiary_screen()
        self.setup_title.opacity=0
        self.settings_difficulty.opacity=0; self.settings_difficulty.disabled=True; self.settings_hardcore.opacity=0; self.settings_hardcore.disabled=True
        self.settings_music.opacity=0; self.settings_music.disabled=True; self.settings_sfx.opacity=0; self.settings_sfx.disabled=True
        self.settings_edit_controls.opacity=0; self.settings_edit_controls.disabled=True; self.settings_layout_reset.opacity=0; self.settings_layout_reset.disabled=True
        for w in (self.setup_difficulty,self.setup_hardcore,self.setup_start,self.setup_back): w.opacity=0; w.disabled=True
        self.slot_title.opacity=0; self.slot_back.opacity=0; self.slot_back.disabled=True
        for b in self.slot_buttons:b.opacity=0; b.disabled=True
        self.net_title.opacity=0; self.net_status.opacity=0
        self.nick_input.opacity=0; self.nick_input.disabled=True; self.ip_input.opacity=0; self.ip_input.disabled=True
        self.join_ip_btn.opacity=0; self.join_ip_btn.disabled=True; self.lobby_title.opacity=0
        for b in self.net_buttons:b.opacity=0; b.disabled=True
        self.net_back.opacity=0; self.net_back.disabled=True
        self.room_search_again.opacity=0; self.room_search_again.disabled=True
        self.player_name_tag.opacity=0
        for b in self.room_buttons:
            b.opacity=0; b.disabled=True
            if b.parent: self.remove_widget(b)
        self.room_buttons=[]

    def show_main_menu(self):
        for control in getattr(self,'menu_buttons',[]): control.reset_touch()
        for control in getattr(self,'bestiary_portraits',[]): control.reset_touch()
        for control in (getattr(self,'bestiary_back',None),getattr(self,'bestiary_book_back',None)):
            if control: control.reset_touch()
        self.room_service.stop(); self.menu_screen='main'; self._hide_subscreens()
        self.restart.opacity=0; self.restart.disabled=True
        self.bestiary_btn.opacity=0; self.bestiary_btn.disabled=True; self.bestiary_panel.opacity=0; self.bestiary_close.opacity=0; self.bestiary_close.disabled=True
        self.menu_title.text='ASHFALL'; self.menu_subtitle.text='THE LAST CHAMBER'
        self.menu_subtitle.opacity=1
        for b in self.menu_buttons:b.opacity=1; b.disabled=False

    def _legacy_save_directories(self):
        dirs=[os.path.dirname(os.path.abspath(self.base_save_path)), os.getcwd(),
              '/storage/emulated/0/ASHFALL', '/storage/emulated/0/ASHFALL/saves',
              '/sdcard/ASHFALL', '/sdcard/ASHFALL/saves']
        app=App.get_running_app()
        if app:
            dirs.append(getattr(app,'user_data_dir',''))
        unique=[]
        for folder in dirs:
            if folder:
                folder=os.path.abspath(folder)
                if folder not in unique: unique.append(folder)
        return unique

    def _import_legacy_save_files(self, destination_slots):
        """Copy older single-save and numbered-slot JSON files into empty slots."""
        imported=[]
        for folder in self._legacy_save_directories():
            for index,dest in enumerate(destination_slots,1):
                candidates=[os.path.join(folder,f'ashfall_slot_{index}.json')]
                if index==1:
                    candidates += [os.path.join(folder,'ashfall_progress.json'),
                                   os.path.join(folder,'save.json'),
                                   os.path.join(folder,'progress.json')]
                if os.path.exists(dest):
                    continue
                for candidate in candidates:
                    try:
                        if not os.path.isfile(candidate) or os.path.abspath(candidate)==os.path.abspath(dest):
                            continue
                        with open(candidate,'r',encoding='utf-8') as src:
                            payload=json.load(src)
                        if not isinstance(payload,dict) or not any(k in payload for k in ('level','health','scrap','ammo')):
                            continue
                        os.makedirs(os.path.dirname(dest),exist_ok=True)
                        shutil.copy2(candidate,dest)
                        with open(dest,'r',encoding='utf-8') as check:
                            copied=json.load(check)
                        if isinstance(copied,dict):
                            imported.append((candidate,dest))
                            break
                    except Exception:
                        logging.exception('LEGACY_SAVE_IMPORT_FAILED: %s',candidate)
        if imported:
            logging.info('Imported %d legacy ASHFALL save(s): %s',len(imported),imported)
        return imported

    def _show_slot_screen(self, action):
        self.menu_screen='slots'; self.slot_action=action; self._hide_subscreens()
        self.menu_title.text='SELECT SAVE SLOT'; self.menu_subtitle.opacity=0
        for b in self.menu_buttons:b.opacity=0; b.disabled=True
        self.slot_title.text='15 SAVE SLOTS  |  '+('Continue campaign' if action=='continue' else 'Start a fresh campaign in selected slot')
        self.slot_title.opacity=1; self.slot_back.opacity=1; self.slot_back.disabled=False
        for i,b in enumerate(self.slot_buttons):
            path=self.slot_paths[i]; level=1; exists=os.path.exists(path)
            difficulty='normal'; hardcore=False
            if exists:
                try:
                    with open(path,'r',encoding='utf-8') as f: data=json.load(f); level=int(data.get('level',1)); difficulty=data.get('difficulty','normal'); hardcore=bool(data.get('hardcore',False))
                except Exception: level=1
            diff_short={'easy':'EASY','normal':'NORMAL','hard':'HARD','impossible':'IMP.'}.get(difficulty,'NORMAL')
            meta=(f'L{level:02d} {diff_short} '+('HC' if hardcore else 'STD')) if exists else 'EMPTY'
            b.caption=f'{i+1:02d}  {meta}'
            b.lbl.text=b.caption; b.opacity=1; b.disabled=False

    def show_continue_slots(self): self._show_slot_screen('continue')
    def show_new_slots(self): self._show_slot_screen('new')

    def choose_slot(self, number):
        self.selected_slot=number; self.game.save_path=self.slot_paths[number-1]
        self.game.sandbox_mode=False; self.game.sandbox_invincible=False; self.game.save_enabled=True
        self._hardcore_death_handled=False
        exists=os.path.isfile(self.game.save_path)
        # A genuinely empty slot always opens the new-save setup, even from PLAY/Continue.
        if self.slot_action=='new' or not exists:
            self._setup_difficulty='normal'; self._setup_hardcore=False
            self.menu_screen='new_setup'; self._hide_subscreens(); self.menu_title.text='NEW CAMPAIGN'
            self.setup_title.text=('This slot will be overwritten.\nChoose difficulty and hardcore mode.' if exists else 'Choose difficulty and hardcore mode.\nDefault difficulty: NORMAL.')
            self.setup_title.opacity=1
            for w in (self.setup_difficulty,self.setup_hardcore,self.setup_start,self.setup_back): w.opacity=1; w.disabled=False
            self._refresh_setup_labels(); self.layout_controls(); return
        try:
            with open(self.game.save_path,'r',encoding='utf-8') as sf:
                save_meta=json.load(sf)
            stored_version=int(save_meta.get('save_format_version',1))
            if stored_version < SAVE_FORMAT_VERSION:
                self.pending_upgrade_slot=number
                self.show_save_upgrade_warning(stored_version)
                return
            if stored_version > SAVE_FORMAT_VERSION:
                self._show_save_problem('This save was created by a newer game version. Update ASHFALL first.')
                return
        except Exception:
            self._show_save_problem('This save file is damaged or unreadable. It has not been changed.')
            return
        loaded=self.game.load_progress()
        if not loaded:
            # Corrupt/unreadable data is treated as an empty slot, not silently started.
            self._setup_difficulty='normal'; self._setup_hardcore=False
            self.menu_screen='new_setup'; self._hide_subscreens(); self.menu_title.text='NEW CAMPAIGN'
            self.setup_title.text='Save could not be read.\nThis slot will be replaced with a new campaign.'
            self.setup_title.opacity=1
            for w in (self.setup_difficulty,self.setup_hardcore,self.setup_start,self.setup_back): w.opacity=1; w.disabled=False
            self._refresh_setup_labels(); self.layout_controls(); return
        self.play_game()

    def show_save_upgrade_warning(self, old_version):
        content=BoxLayout(orientation='vertical',spacing=12,padding=16)
        msg=Label(text=(f'[b]OLD SAVE FORMAT v{old_version}[/b]\\n\\nThis save may be incompatible with this game version.\\nA backup will be created before updating.\\nUpdate this save?'),markup=True,halign='center',valign='middle')
        msg.bind(size=lambda w,s:setattr(w,'text_size',(s[0]-12,s[1]-12)))
        content.add_widget(msg)
        actions=BoxLayout(size_hint_y=None,height=54,spacing=10)
        yes=Button(text='UPDATE SAVE',size_hint_x=.58); no=Button(text='CANCEL',size_hint_x=.42)
        actions.add_widget(yes); actions.add_widget(no); content.add_widget(actions)
        popup=Popup(title='SAVE COMPATIBILITY WARNING',content=content,size_hint=(.88,.48),auto_dismiss=False)
        yes.bind(on_release=lambda *_:(popup.dismiss(),self.update_selected_save()))
        no.bind(on_release=lambda *_:popup.dismiss())
        popup.open(); self.save_upgrade_popup=popup

    def update_selected_save(self):
        number=getattr(self,'pending_upgrade_slot',None)
        if not number:return
        path=self.slot_paths[number-1]
        backup=None
        tmp=path+'.upgrade.tmp'
        try:
            with open(path,'r',encoding='utf-8') as f:data=json.load(f)
            if not isinstance(data,dict): raise ValueError('Save root is not an object')
            old_version=int(data.get('save_format_version',1))
            old_level=int(data.get('level',1))
            if old_level < 1 or old_level > 100:
                raise ValueError('Legacy level is outside the known 1..100 campaign')
            # Convert by old region and relative position inside that region.
            old_region=min(14,max(0,((old_level-1)*15)//99))
            region_start=max(1, int((old_region*99 + 14)//15)+1)
            region_end=min(100, int(((old_region+1)*99 + 14)//15))
            old_span=max(1,region_end-region_start+1)
            local_progress=max(0,min(old_span-1,old_level-region_start))
            local_new=min(9,int((local_progress*10)//old_span))
            migrated_level=150 if old_level==100 else old_region*10+local_new+1
            backup=path+f'.backup_v{old_version}_'+time.strftime('%Y%m%d_%H%M%S')
            shutil.copy2(path,backup)
            if os.path.getsize(backup)!=os.path.getsize(path): raise IOError('Backup verification failed')
            defaults={'health':100,'medkits':2,'ammo':40,'scrap':0,'weapon':'sword',
                'sword_damage':2,'bow_damage':2,'bow_speed':820,'max_health':100,
                'armor_level':0,'dash_damage':3,'supercharge_unlocked':False,
                'auto_attack_unlocked':False,'auto_attack_enabled':False,'in_shop':False,
                'difficulty':'normal','hardcore':False,'bestiary_seen':[],
                'companion_tokens':0,'companion_level':1,'boss_defeated_level':0}
            for key,value in defaults.items(): data.setdefault(key,value)
            data['level']=migrated_level
            data['boss_defeated_level']=0
            data['auto_attack_enabled']=False
            data['save_format_version']=SAVE_FORMAT_VERSION
            data['game_version']='ASHFALL-150'
            data['campaign_levels']=150; data['region_count']=15; data['levels_per_region']=10
            data['migration']={'from_format':old_version,'from_game_level':old_level,
                'legacy_region':old_region,'mapped_level':migrated_level,
                'method':'region-preserving proportional stage mapping'}
            with open(tmp,'w',encoding='utf-8') as f:
                json.dump(data,f,ensure_ascii=False); f.flush(); os.fsync(f.fileno())
            with open(tmp,'r',encoding='utf-8') as f: check=json.load(f)
            if check.get('level')!=migrated_level or check.get('save_format_version')!=SAVE_FORMAT_VERSION:
                raise IOError('Migrated save verification failed')
            os.replace(tmp,path)
            self.game.save_path=path
            if self.game.load_progress(): self.play_game()
            else:
                shutil.copy2(backup,path)
                self._show_save_problem('Migration validation failed. Original save restored from backup: '+os.path.basename(backup))
        except Exception:
            logging.exception('SAVE_UPGRADE_FAILED')
            try:
                if os.path.exists(tmp): os.remove(tmp)
            except Exception: pass
            msg='Save migration failed. The original file was kept unchanged.'
            if backup: msg+=' Backup: '+os.path.basename(backup)
            self._show_save_problem(msg)
        self.pending_upgrade_slot=None

    def _show_save_problem(self,message):
        content=BoxLayout(orientation='vertical',spacing=12,padding=16)
        label=Label(text=message,halign='center',valign='middle')
        label.bind(size=lambda w,s:setattr(w,'text_size',(s[0]-12,s[1]-12)))
        content.add_widget(label)
        close=Button(text='OK',size_hint_y=None,height=48); content.add_widget(close)
        popup=Popup(title='SAVE NOTICE',content=content,size_hint=(.86,.42))
        close.bind(on_release=popup.dismiss); popup.open()

    def _refresh_setup_labels(self):
        names={'easy':'EASY','normal':'NORMAL','hard':'HARD','impossible':'IMPOSSIBLE'}
        self.setup_difficulty.caption='DIFFICULTY: '+names[self._setup_difficulty]; self.setup_difficulty.lbl.text=self.setup_difficulty.caption
        self.setup_hardcore.caption='HARDCORE: '+('ON' if self._setup_hardcore else 'OFF'); self.setup_hardcore.lbl.text=self.setup_hardcore.caption
    def cycle_setup_difficulty(self):
        levels=['easy','normal','hard','impossible']; self._setup_difficulty=levels[(levels.index(self._setup_difficulty)+1)%len(levels)]; self._refresh_setup_labels()
    def toggle_setup_hardcore(self):
        self._setup_hardcore=not self._setup_hardcore; self._refresh_setup_labels()
    def start_new_slot(self):
        self.game.save_path=self.slot_paths[self.selected_slot-1]
        try:
            if os.path.exists(self.game.save_path):os.remove(self.game.save_path)
            tmp=self.game.save_path+'.tmp'
            if os.path.exists(tmp):os.remove(tmp)
        except Exception:logging.exception('Could not clear selected save slot before overwrite')
        self.game.difficulty=self._setup_difficulty; self.game.hardcore=self._setup_hardcore
        self.game.save_enabled=True; self.game.reset_run(); self._hardcore_death_handled=False; self.play_game()
    def _load_controls_layout(self):
        """Load normalized positions for the four movable gameplay controls."""
        try:
            with open(self.controls_layout_path,'r',encoding='utf-8') as f:
                data=json.load(f)
            if isinstance(data,dict):
                self.controls_layout={k:(float(v[0]),float(v[1])) for k,v in data.items()
                    if k in ('left','aim','jump','hit','dash','med','auto','swap') and isinstance(v,(list,tuple)) and len(v)==2}
        except (OSError,ValueError,TypeError):
            self.controls_layout={}

    def _save_controls_layout(self):
        try:
            os.makedirs(os.path.dirname(self.controls_layout_path) or '.',exist_ok=True)
            tmp=self.controls_layout_path+'.tmp'
            with open(tmp,'w',encoding='utf-8') as f:
                json.dump(self.controls_layout,f,indent=2)
            os.replace(tmp,self.controls_layout_path)
            return True
        except Exception:
            logging.exception('CONTROL_LAYOUT_SAVE_FAILED')
            return False

    def begin_controls_edit(self):
        self.controls_edit_mode=True
        self.settings_label.text='DRAG ANY GAMEPLAY CONTROL TO MOVE IT.\nMove joystick, aim, attack, jump, dash, heal, auto and swap.\nTap SAVE when finished.'
        for b in (self.left,self.aim,self.jump,self.hit,self.dash,self.med,self.auto_btn,self.swap_btn):
            b.opacity=1; b.disabled=True
        self.settings_edit_controls.caption='SAVE CONTROL LAYOUT'; self.settings_edit_controls.lbl.text=self.settings_edit_controls.caption
        self.settings_edit_controls.callback=self.finish_controls_edit
        self.settings_layout_reset.opacity=1; self.settings_layout_reset.disabled=False

    def finish_controls_edit(self):
        self.controls_edit_mode=False
        for b in (self.left,self.aim,self.jump,self.hit,self.dash,self.med,self.auto_btn,self.swap_btn): b.disabled=False
        self._save_controls_layout()
        self.settings_edit_controls.caption='EDIT CONTROL LAYOUT'; self.settings_edit_controls.lbl.text=self.settings_edit_controls.caption
        self.settings_edit_controls.callback=self.begin_controls_edit
        self.settings_edit_controls.opacity=1 if self.settings_open else 0
        self.settings_edit_controls.disabled=not self.settings_open
        self.settings_layout_reset.opacity=0; self.settings_layout_reset.disabled=True
        # The four draggable game controls must never remain painted over the
        # main menu after editing has ended. They reappear on the next play_game.
        if self.menu_active:
            for b in (self.left,self.aim,self.jump,self.hit,self.fire,self.dash,self.med,self.auto_btn,self.swap_btn):
                b.opacity=0; b.disabled=True
        self.settings_label.text='CONTROLS\nMove: left joystick\nAim: right joystick\nCombat: sword / bow / dash / heal\nDifficulty changes enemy count, HP and damage.\nHardcore deletes this save after any death.'

    def reset_controls_layout(self):
        self.controls_layout={}
        self._save_controls_layout()
        self.layout_controls()

    def on_touch_down(self,touch):
        if self.controls_edit_mode:
            for name,button in (('left',self.left),('aim',self.aim),('jump',self.jump),('hit',self.hit),('dash',self.dash),('med',self.med),('auto',self.auto_btn),('swap',self.swap_btn)):
                if button.collide_point(*touch.pos):
                    self._layout_drag_uid=touch.uid; self._layout_drag_button=name
                    self._layout_drag_offset=(touch.x-button.x,touch.y-button.y)
                    touch.grab(self); return True
        return super().on_touch_down(touch)

    def on_touch_move(self,touch):
        if self.controls_edit_mode and touch.uid==self._layout_drag_uid:
            button={'left':self.left,'aim':self.aim,'jump':self.jump,'hit':self.hit,'dash':self.dash,'med':self.med,'auto':self.auto_btn,'swap':self.swap_btn}[self._layout_drag_button]
            ox,oy=self._layout_drag_offset
            button.pos=(clamp(touch.x-ox,0,max(0,self.width-button.width)),clamp(touch.y-oy,0,max(0,self.height-button.height)))
            return True
        return super().on_touch_move(touch)

    def on_touch_up(self,touch):
        if self.controls_edit_mode and touch.uid==self._layout_drag_uid:
            try: touch.ungrab(self)
            except Exception: pass
            name=self._layout_drag_button
            button={'left':self.left,'aim':self.aim,'jump':self.jump,'hit':self.hit,'dash':self.dash,'med':self.med,'auto':self.auto_btn,'swap':self.swap_btn}[name]
            self.controls_layout[name]=[button.center_x/max(1,self.width),button.center_y/max(1,self.height)]
            self._layout_drag_uid=None; self._layout_drag_button=None
            return True
        return super().on_touch_up(touch)

    def _refresh_settings_labels(self):
        names={'easy':'EASY','normal':'NORMAL','hard':'HARD','impossible':'IMPOSSIBLE'}
        self.settings_difficulty.caption='DIFFICULTY: '+names.get(self.game.difficulty,'NORMAL'); self.settings_difficulty.lbl.text=self.settings_difficulty.caption
        self.settings_hardcore.caption='HARDCORE: '+('ON' if self.game.hardcore else 'OFF'); self.settings_hardcore.lbl.text=self.settings_hardcore.caption
        self.settings_music.caption='MUSIC: '+('ON' if self.audio.music_enabled else 'OFF'); self.settings_music.lbl.text=self.settings_music.caption
        self.settings_sfx.caption='SOUND: '+('ON' if self.audio.sfx_enabled else 'OFF'); self.settings_sfx.lbl.text=self.settings_sfx.caption
    def toggle_music(self):
        self.audio.toggle_music(); self._refresh_settings_labels()
    def toggle_sfx(self):
        self.audio.toggle_sfx(); self._refresh_settings_labels()
    def cycle_difficulty(self):
        levels=['easy','normal','hard','impossible']; self.game.difficulty=levels[(levels.index(self.game.difficulty)+1)%len(levels)]
        if self.game.save_enabled: self.game.save_progress()
        self._refresh_settings_labels()
    def toggle_hardcore(self):
        self.game.hardcore=not self.game.hardcore
        if self.game.save_enabled: self.game.save_progress()
        self._refresh_settings_labels()

    def _draw_sandbox_panel(self,*_):
        self.sandbox_panel_bg.pos=self.sandbox_panel.pos; self.sandbox_panel_bg.size=self.sandbox_panel.size
        self.sandbox_panel_border.rounded_rectangle=(self.sandbox_panel.x,self.sandbox_panel.y,self.sandbox_panel.width,self.sandbox_panel.height,12)

    def toggle_sandbox_menu(self):
        if not self.game.sandbox_mode:
            return
        self.sandbox_menu_open = not self.sandbox_menu_open
        # Keep the toggle as the only attached sandbox widget while the menu
        # is closed. The toolbox panel and its buttons are attached only while
        # open, so they cannot intercept gameplay touches after closing.
        self._set_sandbox_controls(True)
        self.layout_controls()
        if self.sandbox_menu_open:
            self.show_sandbox_tab(self.sandbox_tab)

    def select_sandbox_region(self,region):
        # This is only a roster filter. Never alter the active Sandbox arena.
        self.sandbox_region=max(0,min(14,int(region)))
        self.sandbox_monster_region_selected=True
        self.show_sandbox_tab('MONSTERS')

    def back_to_sandbox_regions(self):
        self.sandbox_monster_region_selected=False
        self.show_sandbox_tab('MONSTERS')

    def select_sandbox_boss_region(self,region):
        # Boss region selection is Sandbox-only and never changes the arena.
        self.sandbox_region=max(0,min(14,int(region)))
        self.sandbox_boss_region_selected=True
        self.show_sandbox_tab('BOSSES')

    def back_to_sandbox_boss_regions(self):
        self.sandbox_boss_region_selected=False
        self.show_sandbox_tab('BOSSES')

    def show_sandbox_tab(self,tab):
        if tab != 'MONSTERS':
            self.sandbox_monster_region_selected=False
        if tab != 'BOSSES':
            self.sandbox_boss_region_selected=False
        self.sandbox_tab=tab; g=self.game; defs=[]
        if tab=='MONSTERS':
            region=max(0,min(14,int(getattr(self,'sandbox_region',g.region_index()))))
            self.sandbox_region=region
            if not self.sandbox_monster_region_selected:
                defs=[('REGION %02d  |  %s'%(i+1,name),lambda r=i:self.select_sandbox_region(r))
                      for i,name in enumerate(GameView.REGION_NAMES)]
            else:
                defs=[('BACK TO REGIONS',self.back_to_sandbox_regions)]
                # Include every level-exclusive creature belonging to these ten
                # levels, plus the legacy regional roster. No cross-region pool.
                first=region*10
                roster=[]
                for level_roster in GameView.LEVEL_ENEMY_ROSTERS[first:first+10]:
                    for species in level_roster:
                        if species not in roster: roster.append(species)
                for species in GameView.REGION_ENEMY_ROSTERS[region]:
                    if species not in roster: roster.append(species)
                for name in roster:
                    defs.append((name.replace('_',' ').upper(),lambda n=name:g.sandbox_spawn_species(n)))
                defs.append(('MIMIC',lambda r=region:g.sandbox_spawn_mimic(r)))
                defs.append(('CLEAR ALL ENEMIES',g.sandbox_clear_enemies))
        elif tab=='BOSSES':
            region=max(0,min(14,int(getattr(self,'sandbox_region',g.region_index()))))
            if not self.sandbox_boss_region_selected:
                defs=[('REGION %02d  |  %s'%(i+1,name),lambda r=i:self.select_sandbox_boss_region(r))
                      for i,name in enumerate(GameView.REGION_NAMES)]
                defs.append(('FINAL BOSS  |  FORTRESS REGENT',g.sandbox_spawn_final_boss))
            else:
                defs=[('BACK TO REGIONS',self.back_to_sandbox_boss_regions),
                      (GameView.REGION_BOSSES[region],lambda r=region:g.sandbox_spawn_regional_boss(r)),
                      ('FINAL BOSS  |  FORTRESS REGENT',g.sandbox_spawn_final_boss),
                      ('CLEAR ALL ENEMIES',g.sandbox_clear_enemies)]
        elif tab=='UPGRADES':
            defs=[('ALL UPGRADES',g.sandbox_give_upgrades),('HEALTH +50',lambda:setattr(g,'health',min(g.max_health,g.health+50))),('MAX HEALTH +50',lambda:(setattr(g,'max_health',g.max_health+50),setattr(g,'health',g.max_health))),('ARMOR +1',lambda:setattr(g,'armor_level',g.armor_level+1)),('SWORD DAMAGE +2',lambda:setattr(g,'sword_damage',g.sword_damage+2)),('BOW DAMAGE +2',lambda:setattr(g,'bow_damage',g.bow_damage+2)),('DASH DAMAGE +2',lambda:setattr(g,'dash_damage',g.dash_damage+2)),('UNLOCK SUPERCHARGE',lambda:setattr(g,'supercharge_unlocked',True)),('UNLOCK AUTO ATTACK',lambda:(setattr(g,'auto_attack_unlocked',True),setattr(g,'auto_attack_enabled',True))),('AMMO +100',lambda:setattr(g,'ammo',g.ammo+100)),('MEDKITS +10',lambda:setattr(g,'medkits',g.medkits+10)),('SCRAP +100',lambda:setattr(g,'scrap',min(300,g.scrap+100))),('GOD MODE: ON/OFF',self.toggle_sandbox_god)]
        elif tab=='ALLIES':
            defs=[('SPAWN SWORDSMAN',lambda:g.sandbox_give_companion('swordsman')),('SPAWN ARCHER',lambda:g.sandbox_give_companion('archer')),('REMOVE ALL COMPANIONS',lambda:(g.companions.clear(),setattr(g,'companion_tokens',0),g.say('ALL COMPANIONS REMOVED')))]
        elif tab=='CRATES':
            defs=[('SPAWN 1 REGIONAL CRATE',lambda:g.sandbox_spawn_crates(1)),('SPAWN 5 REGIONAL CRATES',lambda:g.sandbox_spawn_crates(5)),('SPAWN 10 REGIONAL CRATES',lambda:g.sandbox_spawn_crates(10)),('SPAWN MIMIC',g.sandbox_spawn_mimic),('CLEAR CRATES',lambda:(g.crates.clear(),g.say('CRATES CLEARED')))]
        elif tab=='WORLD':
            defs=[(name.title(),lambda r=i:g.sandbox_set_environment(r)) for i,name in enumerate(GameView.REGION_NAMES)]
            defs += [('RESET ARENA',lambda:(g.make_level(),setattr(g,'exit_x',g.world_w+10000),g.say('ARENA RESET')))]
        for b in self.sandbox_tabs:
            active=b.caption==tab; b.fill=(.48,.34,.19,.99) if active else (.20,.31,.25,.98)
        self.sandbox_defs=defs; self.sandbox_page=0
        self._render_sandbox_page()

    def change_sandbox_page(self,delta):
        pages=max(1,(len(self.sandbox_defs)+8)//9)
        self.sandbox_page=max(0,min(pages-1,self.sandbox_page+delta)); self._render_sandbox_page()

    def _render_sandbox_page(self):
        defs=self.sandbox_defs; start=self.sandbox_page*9
        pages=max(1,(len(defs)+8)//9)
        if self.sandbox_tab=='MONSTERS':
            if self.sandbox_monster_region_selected:
                heading='SANDBOX  |  %s  |  %d / %d'%(GameView.REGION_NAMES[self.sandbox_region],self.sandbox_page+1,pages)
            else:
                heading='SANDBOX  |  SELECT MONSTER REGION  |  %d / %d'%(self.sandbox_page+1,pages)
        elif self.sandbox_tab=='BOSSES':
            if self.sandbox_boss_region_selected:
                heading='SANDBOX BOSSES  |  %s  |  %d / %d'%(GameView.REGION_NAMES[self.sandbox_region],self.sandbox_page+1,pages)
            else:
                heading='SANDBOX BOSSES  |  SELECT REGION  |  %d / %d'%(self.sandbox_page+1,pages)
        else:
            heading='SANDBOX TOOLBOX  |  %d / %d'%(self.sandbox_page+1,pages)
        self.sandbox_title.text=heading
        for i,b in enumerate(self.sandbox_items):
            if start+i<len(defs):
                caption,cb=defs[start+i]
                # Creature cards reuse the actual bestiary portrait renderer.
                clean=caption
                for glyph in ('👣','❄','🏹','⬛','☠','♛','👑','◆','🌄','📦','🗡'):
                    clean=clean.replace(glyph,'')
                clean=clean.strip()
                kind='drifter'
                if self.sandbox_tab in ('MONSTERS','BOSSES') and clean=='BACK TO REGIONS':
                    kind=None
                elif self.sandbox_tab=='BOSSES' and clean.startswith('REGION '):
                    kind=None
                elif self.sandbox_tab=='BOSSES' and 'FORTRESS REGENT' in clean:
                    kind='boss'
                elif self.sandbox_tab=='BOSSES' and self.sandbox_boss_region_selected:
                    # Regional summon card must preview MINI_BOSS; the final
                    # Fortress Regent above remains a separate boss portrait.
                    kind='mini_boss'
                elif self.sandbox_tab=='MONSTERS':
                    if clean.startswith('SHIVER'): kind='shiver'
                    elif clean.startswith('BOWTORN'): kind='bowtorn'
                    elif clean.startswith('DEEP DRIFTER'): kind='deep_drifter'
                    elif clean.startswith('NIGHTMARE'): kind='nightmare'
                    elif clean.startswith('SKYREND'): kind='skyrend'
                    elif clean.startswith('MINI-BOSS'): kind='mini_boss'
                    elif clean.startswith('BOSS'): kind='boss'
                    elif clean=='MIMIC': kind='mimic'
                    else:
                        match=next((n for n in GameView.REGION_ENEMY_DATA if n.replace('_',' ').upper() in clean),None)
                        if match: kind=match
                if ((self.sandbox_tab=='MONSTERS' and self.sandbox_monster_region_selected) or
                    (self.sandbox_tab=='BOSSES' and kind in ('boss','mini_boss'))) and clean!='BACK TO REGIONS':
                    b.set_creature(kind)
                    if b.creature_model is not None:
                        b.creature_model.set_region((14 if 'FORTRESS REGENT' in clean else self.sandbox_region) if self.sandbox_tab=='BOSSES' else self.sandbox_region)
                else:
                    b.set_creature(None)
                    low=clean.lower()
                    if self.sandbox_tab=='UPGRADES':
                        if 'max health' in low: icon='max_health'
                        elif 'health' in low: icon='health'
                        elif 'armor' in low: icon='armor'
                        elif 'sword' in low: icon='sword'
                        elif 'bow' in low: icon='bow'
                        elif 'dash' in low: icon='dash'
                        elif 'supercharge' in low: icon='super'
                        elif 'auto' in low: icon='auto'
                        elif 'ammo' in low: icon='ammo'
                        elif 'medkit' in low: icon='medkit'
                        elif 'scrap' in low: icon='scrap'
                        elif 'god' in low: icon='god'
                        else: icon='super'
                    elif self.sandbox_tab=='ALLIES': icon='archer' if 'archer' in low else ('swordsman' if 'swordsman' in low else 'clear')
                    elif self.sandbox_tab=='CRATES': icon='crate' if 'crate' in low else 'clear'
                    elif self.sandbox_tab in ('MONSTERS','BOSSES'): icon='world' if clean.startswith('REGION ') else 'clear'
                    else: icon='world' if 'reset' not in low else 'clear'
                    b.icon_kind=icon; b.draw_tool()
                b.caption=clean; b.lbl.text=clean; b.callback=cb
                b.opacity=1; b.disabled=False
            else:
                # Clear every part of an unused slot. Otherwise reopening the
                # panel can reveal the previous tab's icon/portrait when the
                # panel visibility is restored.
                b.set_creature(None)
                b.caption=''; b.lbl.text=''; b.callback=lambda:None
                b.icon_kind='health'
                # Keep canvas.before intact: GameActionButton draws its card
                # background there. Only the tool/portrait layer is transient.
                b.canvas.after.clear()
                b.opacity=0; b.disabled=True

    def toggle_sandbox_god(self):
        self.game.sandbox_invincible=not self.game.sandbox_invincible
        self.game.say('GOD MODE ON' if self.game.sandbox_invincible else 'GOD MODE OFF')

    def start_sandbox(self):
        self.room_service.stop(); self._hide_subscreens()
        self.game.save_enabled=False; self.game.save_path=None
        self.game.start_sandbox(); self.sandbox_menu_open=False; self.menu_active=False; self.settings_open=False; self.game.menu_preview=False
        self.menu_shade.opacity=0; self.menu_title.opacity=0; self.menu_subtitle.opacity=0
        for b in self.menu_buttons:b.opacity=0; b.disabled=True
        for gear in self.gears:gear.opacity=0
        self._set_sandbox_controls(True); self.sync(0); self.game.draw_scene()

    def exit_sandbox(self):
        self._set_sandbox_controls(False); self.game.sandbox_mode=False
        self.game.paused=True; self.open_menu()

    def _set_sandbox_controls(self, visible):
        """Attach only the sandbox widgets that should currently receive input."""
        menu_widgets = [self.sandbox_panel, self.sandbox_title,
                        self.sandbox_close, self.sandbox_exit,
                        self.sandbox_prev, self.sandbox_next,
                        *self.sandbox_tabs, *self.sandbox_items]

        if not visible:
            self.sandbox_menu_open = False
            self.sandbox_panel.size = (0, 0)
            self.sandbox_panel.opacity = 0
            self.sandbox_panel.disabled = True
            for widget in menu_widgets:
                widget.opacity = 0
                widget.disabled = True
                if widget.parent is self:
                    self.remove_widget(widget)
            self.sandbox_toggle.opacity = 0
            self.sandbox_toggle.disabled = True
            if self.sandbox_toggle.parent is self:
                self.remove_widget(self.sandbox_toggle)
            return

        # Sandbox is active: the small toggle must always remain available.
        if self.sandbox_toggle.parent is None:
            self.add_widget(self.sandbox_toggle)
        self.sandbox_toggle.opacity = 0 if self.sandbox_menu_open else 1
        self.sandbox_toggle.disabled = self.sandbox_menu_open

        if self.sandbox_menu_open:
            # Panel first, then controls above it (Kivy index 0 is front-most).
            if self.sandbox_panel.parent is None:
                self.add_widget(self.sandbox_panel)
            for widget in menu_widgets[1:]:
                if widget.parent is None:
                    self.add_widget(widget)
            self.sandbox_panel.opacity = 1
            self.sandbox_panel.disabled = False
            for widget in menu_widgets[1:]:
                if widget in self.sandbox_items:
                    # Only populated slots should become visible when the
                    # sandbox panel is opened; empty slots stay fully hidden.
                    widget.opacity = 1 if widget.caption else 0
                    widget.disabled = not bool(widget.caption)
                else:
                    widget.opacity = 1
                    widget.disabled = False
        else:
            # Closed state: remove every large hit target, not merely hide it.
            self.sandbox_panel.size = (0, 0)
            self.sandbox_panel.opacity = 0
            self.sandbox_panel.disabled = True
            for widget in menu_widgets:
                widget.opacity = 0
                widget.disabled = True
                if widget.parent is self:
                    self.remove_widget(widget)

    def show_network_menu(self):
        self.room_service.stop(); self.menu_screen='network'; self._hide_subscreens()
        for b in self.menu_buttons:b.opacity=0; b.disabled=True
        self.menu_title.text='LOCAL MULTIPLAYER'; self.menu_subtitle.opacity=0
        self.net_title.text='Choose your nickname, then host or join a room.\nFor direct join, enter the host IP below.'
        self.net_title.opacity=1; self.net_status.text='Choose your nickname before connecting.'; self.net_status.opacity=1
        self.nick_input.opacity=1; self.nick_input.disabled=False; self.ip_input.opacity=1; self.ip_input.disabled=False; self.join_ip_btn.opacity=1; self.join_ip_btn.disabled=False
        for b in self.net_buttons:b.opacity=1; b.disabled=False
        self.net_back.opacity=0; self.net_back.disabled=True
        self.room_search_again.opacity=0; self.room_search_again.disabled=True

    def set_room_status(self, message):
        self.room_status=message
        if hasattr(self,'net_status') and self.menu_screen in ('network','rooms','lobby'):
            self.net_status.text=message; self.net_status.opacity=1
        if message.startswith('COULD NOT JOIN ROOM:'):
            self.show_network_menu()
            self.net_status.text=message; self.net_status.opacity=1
        if message.startswith('PLAYER_READY:') or message.startswith('MATCH_READY:'):
            self.lobby_title.text='[b]PLAYER CONNECTED[/b]\n'+message.split(':',1)[1]+'\n\nStarting co-op match...'
            Clock.schedule_once(lambda _dt:self._start_network_match(),.35)

    def host_room(self, mode):
        nick=(self.nick_input.text.strip() or 'HOST')[:16]
        self.local_nick=nick; self.network_match_started=False
        self.room_mode=mode
        ip=self.room_service.local_ip()
        if not self.room_service.start_host(mode, 'ASHFALL '+mode.upper(), nick):
            message='COULD NOT HOST ROOM: '+(self.room_service.last_host_error or 'network startup failed')
            self.show_network_menu()
            self.net_status.text=message; self.net_status.opacity=1
            return
        self.menu_screen='lobby'; self._hide_subscreens()
        self.lobby_title.text='[b]SAFE LOBBY[/b]\nWaiting for player 2...\n\nHOST: '+nick+'\nSHARE IP: '+ip+'\nPORT: 38572\n\nNo monsters. The match starts when the second player joins.'
        self.lobby_title.opacity=1; self.net_status.text='WAITING FOR PLAYER 2'; self.net_status.opacity=1
        self.net_back.opacity=0; self.net_back.disabled=True

    def join_direct_ip(self):
        nick=(self.nick_input.text.strip() or 'PLAYER 2')[:16]
        ip=self.ip_input.text.strip()
        if not ip:
            self.set_room_status('Enter the host IP address first.'); return
        self._begin_join({'ip':ip,'port':self.room_service.LOBBY_PORT,'name':'DIRECT IP ROOM'},nick)

    def _begin_join(self, room, nick):
        self.local_nick=nick; self.network_match_started=False; self.menu_screen='lobby'; self._hide_subscreens()
        self.lobby_title.text='[b]SAFE LOBBY[/b]\nConnecting to host...\n\nPLAYER: '+nick+'\n\nWaiting for the host to start the match.'
        self.lobby_title.opacity=1; self.net_status.text='CONNECTING...'; self.net_status.opacity=1
        self.room_service.join(room,nick)

    def _start_network_match(self):
        if getattr(self,'network_match_started',False): return
        self.network_match_started=True
        mode=self.room_mode if self.room_service.net_role=='host' else self.room_service.remote_mode
        self.room_mode=mode
        if mode=='sandbox':
            self.game.start_sandbox(); self.game.save_enabled=False
        else:
            self.game.sandbox_mode=False; self.game.save_enabled=False; self.game.reset_run()
        self.play_game()
        self.game.save_enabled=False
        self.game.say('CO-OP CONNECTED — '+str(self.local_nick).upper())

    def find_rooms(self):
        self.menu_screen='rooms'; self._hide_subscreens()
        self.net_title.text='SEARCHING LOCAL WI-FI / HOTSPOT FOR ASHFALL ROOMS...'
        self.net_title.opacity=1; self.net_status.text='Searching for 4 seconds...'; self.net_status.opacity=1
        # Keep direct-IP join available on the room-search screen as well.
        self.nick_input.opacity=1; self.nick_input.disabled=False
        self.ip_input.opacity=1; self.ip_input.disabled=False
        self.join_ip_btn.opacity=1; self.join_ip_btn.disabled=False
        self.net_back.opacity=1; self.net_back.disabled=False
        self.room_search_again.opacity=1; self.room_search_again.disabled=False
        self.room_service.search(4.0)
        self.layout_controls()

    def show_found_rooms(self, rooms):
        if self.menu_screen!='rooms':return
        self.net_title.text='FOUND ROOMS' if rooms else 'NO ROOMS FOUND'
        self.net_title.opacity=1
        for b in self.room_buttons:
            if b.parent:self.remove_widget(b)
        self.room_buttons=[]
        for i,room in enumerate(rooms[:4]):
            label=f"{room.get('name','ASHFALL ROOM')} — {str(room.get('mode','campaign')).upper()} — {room.get('players',1)}/{room.get('max_players',2)}"
            b=GameActionButton(label,lambda r=room:self.join_room(r),(.22,.31,.25,.98),menu_style=True)
            self.add_widget(b); self.room_buttons.append(b)
        self.set_room_status(f'{len(rooms)} room(s) found. Select one to connect to its lobby.')
        self.layout_controls()

    def join_room(self, room):
        nick=(self.nick_input.text.strip() or 'PLAYER 2')[:16]
        self._begin_join(room,nick)

    def open_menu(self):
        for control in getattr(self,'menu_buttons',[]): control.reset_touch()
        for control in getattr(self,'bestiary_portraits',[]): control.reset_touch()
        for control in (getattr(self,'bestiary_back',None),getattr(self,'bestiary_book_back',None)):
            if control: control.reset_touch()
        self._set_sandbox_controls(False); self.room_service.stop(); self.network_match_started=False; self.menu_screen='main'; self._hide_subscreens()
        self.restart.opacity=0; self.restart.disabled=True
        self.bestiary_btn.opacity=0; self.bestiary_btn.disabled=True; self.bestiary_panel.opacity=0; self.bestiary_close.opacity=0; self.bestiary_close.disabled=True
        self.menu_title.text='ASHFALL'; self.menu_subtitle.text='THE LAST CHAMBER'
        self.menu_active=True; self.settings_open=False; self.game.paused=True; self.game.menu_preview=True; self.game.menu_camera_t=0.0; self.game.camera=0.0
        for w in self.menu_buttons:w.opacity=1; w.disabled=False
        self.menu_title.opacity=1; self.menu_subtitle.opacity=1; self.menu_shade.opacity=0
        self.settings_label.opacity=0; self.settings_brightness_title.opacity=0; self.settings_brightness.opacity=0; self.settings_brightness_value.opacity=0
        self.settings_difficulty.opacity=0; self.settings_difficulty.disabled=True; self.settings_hardcore.opacity=0; self.settings_hardcore.disabled=True
        self.settings_music.opacity=0; self.settings_music.disabled=True; self.settings_sfx.opacity=0; self.settings_sfx.disabled=True
        self.settings_back.opacity=0; self.settings_back.disabled=True
        for gear in self.gears:gear.opacity=1
        self.left.opacity=0; self.aim.opacity=0
        self.left.reset_touch(); self.aim.reset_touch(); self.last_aim_input=None
        for b in self.buttons:b.opacity=0; b.disabled=True
        self.swap_btn.opacity=0; self.swap_btn.disabled=True; self.pause_btn.opacity=0; self.pause_btn.disabled=True
        self.hud.opacity=0; self.notice.opacity=0; self.objective.opacity=0
        for b in self.shop_buttons:b.opacity=0; b.disabled=True
        for b in self.shop_category_buttons:b.opacity=0; b.disabled=True
        for b in self.shop_nav_buttons:b.opacity=0; b.disabled=True
    def set_shop_category(self,category):
        self.shop_category=category
        self.sync(0)
    def exit_shop_to_menu(self):
        if not self.game.in_shop:return
        # Return to the main menu without losing the safe-room state.
        self.game.save_progress()
        self.open_menu()
    def set_fire(self,v):
        g=self.game
        if v:
            g.fire_held=True; g.bow_charge_t=0.0; g.bow_charge_fired=False
        else:
            if g.weapon=='bow' and g.supercharge_unlocked and g.fire_held and not g.bow_charge_fired and g.bow_charge_t<2.0:
                g.shoot(supercharge=False)
            g.fire_held=False; g.bow_charge_t=0.0; g.bow_charge_fired=False
    def play_game(self):
        self._set_sandbox_controls(False); self._hide_subscreens(); self.game.sandbox_mode=False; self.game.save_enabled=True
        self.menu_active=False; self.settings_open=False; self.game.menu_preview=False; self.game.paused=False
        self.player_name_tag.opacity=1 if self.room_service.net_role in ('host','client') else 0
        self.menu_shade.opacity=0; self.menu_title.opacity=0; self.menu_subtitle.opacity=0
        for w in self.menu_buttons:w.opacity=0; w.disabled=True
        for gear in self.gears:gear.opacity=0
        self.settings_label.opacity=0; self.settings_brightness_title.opacity=0; self.settings_brightness.opacity=0; self.settings_brightness_value.opacity=0
        self.settings_back.opacity=0; self.settings_back.disabled=True
        self.sync(0)
        self.game.draw_scene()
        self.game.say('LEVEL %02d — %s'%(self.game.level,self.game.stage_name()))
    def new_game(self):
        self.show_new_slots()
    def open_settings(self):
        self.settings_open=True
        for w in self.menu_buttons:w.opacity=0; w.disabled=True
        self.menu_title.text='SETTINGS'; self.menu_subtitle.opacity=0
        self.settings_label.opacity=1; self.settings_brightness_title.opacity=1; self.settings_brightness.opacity=1; self.settings_brightness_value.opacity=1
        self.settings_difficulty.opacity=1; self.settings_difficulty.disabled=False; self.settings_hardcore.opacity=1; self.settings_hardcore.disabled=False
        self.settings_music.opacity=1; self.settings_music.disabled=False; self.settings_sfx.opacity=1; self.settings_sfx.disabled=False
        self.settings_edit_controls.opacity=1; self.settings_edit_controls.disabled=False; self.settings_layout_reset.opacity=0; self.settings_layout_reset.disabled=True; self._refresh_settings_labels()
        self.settings_back.opacity=1; self.settings_back.disabled=False
        for gear in self.gears:gear.opacity=1
    def set_menu_brightness(self, _slider, value):
        # Higher value means a brighter menu (less dark overlay).
        shade_alpha = 0.0  # Menu uses the live cinematic level background.
        if hasattr(self, 'menu_shade_color'):
            self.menu_shade_color.a = shade_alpha
        if hasattr(self, 'settings_brightness_value'):
            self.settings_brightness_value.text = str(int(round(value))) + '%'

    def close_settings(self):
        self.settings_open=False; self.menu_title.text='ASHFALL'; self.menu_subtitle.opacity=1
        self.settings_label.opacity=0; self.settings_brightness_title.opacity=0; self.settings_brightness.opacity=0; self.settings_brightness_value.opacity=0
        self.settings_back.opacity=0; self.settings_back.disabled=True
        self.settings_difficulty.opacity=0; self.settings_difficulty.disabled=True; self.settings_hardcore.opacity=0; self.settings_hardcore.disabled=True
        self.settings_music.opacity=0; self.settings_music.disabled=True; self.settings_sfx.opacity=0; self.settings_sfx.disabled=True
        self.settings_edit_controls.opacity=0; self.settings_edit_controls.disabled=True; self.settings_layout_reset.opacity=0; self.settings_layout_reset.disabled=True
        if self.controls_edit_mode: self.finish_controls_edit()
        for w in self.menu_buttons:w.opacity=1; w.disabled=False
    def exit_game(self):
        app=App.get_running_app()
        if app:app.stop()
    def swap_weapon(self):
        # Defer the visual weapon-state transition until after touch dispatch.
        # This also gives us flushed markers immediately before and after it.
        logging.info('SWAP_CALLBACK_ENTER')
        for handler in logging.getLogger().handlers: handler.flush()
        Clock.schedule_once(self._apply_weapon_swap, 0)

    def _apply_weapon_swap(self, _dt=0):
        try:
            old_weapon = self.game.weapon
            new_weapon = 'bow' if old_weapon == 'sword' else 'sword'
            logging.info('SWAP_APPLY_BEGIN old=%s new=%s', old_weapon, new_weapon)
            for handler in logging.getLogger().handlers: handler.flush()
            # Keep the operation deliberately minimal; select_weapon only changes
            # the weapon id and HUD message, with no graphics allocation here.
            self.game.select_weapon(new_weapon)
            self.audio.sfx('swap')
            logging.info('SWAP_APPLY_END weapon=%s', self.game.weapon)
            for handler in logging.getLogger().handlers: handler.flush()
        except BaseException:
            logging.exception('SWAP_APPLY_EXCEPTION')
            for handler in logging.getLogger().handlers: handler.flush()
    def toggle_auto_attack(self):
        g=self.game
        if not g.auto_attack_unlocked:
            g.say('AUTO ATTACK LOCKED — BUY FOR 300 SCRAP IN SHOP')
            return
        if g.in_shop or g.paused or g.dead:
            return
        g.auto_attack_enabled=not g.auto_attack_enabled
        g.say('AUTO ATTACK ON' if g.auto_attack_enabled else 'AUTO ATTACK OFF')
        g.save_progress()

    def set_hit(self,v):
        g=self.game
        if not v:
            g.hit_held=False
            return
        if g.weapon!='sword' or g.in_shop or g.paused or g.dead:
            g.hit_held=False
            return
        # Execute the first swing immediately; the regular update loop still
        # handles held attacks after the existing cooldown expires.
        if not g.hit_held:
            g.hit_held=True
            g.melee()
    def set_direction(self,direction,pressed):
        self.direction_buttons[direction]=pressed
        self.game.move[0]=float(self.direction_buttons[1])-float(self.direction_buttons[-1])
    def set_jump(self,pressed):
        self.game.move[1]=1.0 if pressed else 0.0
        if pressed:self.audio.sfx('jump')
    def restart_game(self):
        g=self.game
        if g.won:
            g.reset_run()
        else:
            # Retry the current chamber; never throw away ten levels of progress.
            g.health=g.max_health; g.dead=False; g.won=False; g.in_shop=False; g.final_shop_battle=False
            g.merchant_returned=False; g.merchant_return_t=0; g.med_use_t=0; g.fire_held=False; g.hit_held=False
            g.make_level(); g.save_progress()
        self.restart.lbl.text='RESTART'
    def layout_controls(self,*_):
        w,h=self.size; unit=min(w,h); btn=unit*.135
        # Thumb controls are separated into clear, non-overlapping zones.
        self.left.size=(unit*.27,unit*.27); self.left.pos=(w*.035,h*.075)
        self.move_left.size=(1,1); self.move_left.pos=(-20,-20); self.move_left.opacity=0; self.move_left.disabled=True
        self.move_right.size=(1,1); self.move_right.pos=(-20,-20); self.move_right.opacity=0; self.move_right.disabled=True
        self.jump.size=(btn,btn); self.jump.pos=(w-btn*1.18,h*.39)
        self.aim.size=(unit*.22,unit*.22); self.aim.pos=(w-unit*.22-btn*1.48,h*.075)
        self.hit.size=(btn,btn); self.hit.pos=(w-btn*1.12,h*.075)
        self.fire.size=(btn,btn); self.fire.pos=self.hit.pos
        self.dash.size=(btn*.82,btn*.82); self.dash.pos=(w-btn*2.30,h*.40)
        self.med.size=(btn*.76,btn*.76); self.med.pos=(w-btn*1.18,h*.20)
        self.auto_btn.size=(btn*.62,btn*.62); self.auto_btn.pos=(w-btn*1.18,h*.306)
        # A single small button cycles sword <-> bow; kept beside the HUD.
        swap=btn*.62
        self.swap_btn.size=(swap,swap); self.swap_btn.pos=(w-btn*2.05,h*.245)
        # User positions are stored as normalized centers, so they adapt to any screen size.
        movable={'left':self.left,'aim':self.aim,'jump':self.jump,'hit':self.hit,'dash':self.dash,'med':self.med,'auto':self.auto_btn,'swap':self.swap_btn}
        for key,control in movable.items():
            if key in self.controls_layout:
                nx,ny=self.controls_layout[key]
                control.pos=(clamp(nx*w-control.width*.5,0,max(0,w-control.width)),clamp(ny*h-control.height*.5,0,max(0,h-control.height)))
        self.fire.pos=self.hit.pos
        self.objective.size=(w*.22,h*.17); self.objective.pos=(w*.75,h*.64)
        self.objective.font_size=max(10,unit*.018); self.objective.text_size=self.objective.size
        shop_w=min(w*.31,btn*2.35); shop_h=btn*.58
        tab_w=min(w*.16,btn*1.30); tab_h=btn*.55
        for i,b in enumerate(self.shop_category_buttons):
            b.size=(tab_w,tab_h); b.pos=(w*.5-tab_w*1.58+i*tab_w*1.08,h*.61)
        category_rows={'weapons':0,'abilities':0,'health':0,'companions':0}
        for b in self.shop_buttons:
            row=category_rows[b.shop_category]//2; col=category_rows[b.shop_category]%2
            category_rows[b.shop_category]+=1
            b.size=(shop_w,shop_h); b.pos=(w*.5-shop_w*1.04+col*shop_w*1.08,h*.43-row*shop_h*1.18)
        nav_w=min(w*.28,btn*2.05); nav_h=btn*.58
        for i,b in enumerate(self.shop_nav_buttons):
            b.size=(nav_w,nav_h); b.pos=(w*.5-nav_w*1.04+i*nav_w*1.08,h*.075)
        self.shop_title.size=(w*.70,h*.09); self.shop_title.pos=(w*.15,h*.76)
        self.shop_title.font_size=max(16,unit*.035); self.shop_title.text_size=self.shop_title.size
        self.hud.size=(w*.48,h*.06); self.hud.pos=(w*.36,h*.89); self.hud.font_size=max(10,unit*.018); self.hud.text_size=self.hud.size
        self.notice.size=(w*.5,h*.07); self.notice.pos=(w*.25,h*.79); self.notice.font_size=max(13,unit*.027); self.notice.text_size=self.notice.size
        self.restart.size=(btn*1.6,btn*.7); self.restart.pos=(w*.42,h*.43)
        self.pause_btn.size=(btn*.95,btn*.48); self.pause_btn.pos=(w-btn*1.10,h*.90)
        self.bestiary_btn.size=(btn*1.20,btn*.48); self.bestiary_btn.pos=(w-btn*2.42,h*.90)
        self.bestiary_panel.size=(w*.76,h*.76); self.bestiary_panel.pos=(w*.12,h*.15)
        self.bestiary_panel.text_size=(w*.73,h*.72)
        self.bestiary_panel.font_size=max(10,unit*.018)
        self.bestiary_close.size=(btn*1.10,btn*.48); self.bestiary_close.pos=(w*.78,h*.12)
        self.menu_title.size=(w*.48,h*.16); self.menu_title.pos=(w*.08,h*.70); self.menu_title.font_size=max(28,unit*.085)
        self.menu_subtitle.size=(w*.45,h*.07); self.menu_subtitle.pos=(w*.09,h*.65); self.menu_subtitle.font_size=max(12,unit*.027)
        self.gears[0].size=(unit*.22,unit*.22); self.gears[0].pos=(w*.025,h*.025)
        self.gears[1].size=(unit*.14,unit*.14); self.gears[1].pos=(w*.19,h*.035)
        menu_w=min(w*.29,unit*.40); menu_h=btn*.60
        for i,b in enumerate(self.menu_buttons):
            b.size=(menu_w,menu_h); b.pos=(w-menu_w-w*.07,h*.70-i*(menu_h*1.17))
        if hasattr(self,'bestiary_title'):
            self.bestiary_title.size=(w*.78,h*.10); self.bestiary_title.pos=(w*.11,h*.84); self.bestiary_title.font_size=max(18,unit*.045); self.bestiary_title.text_size=self.bestiary_title.size
            if self.menu_screen=='bestiary' and self.bestiary_model.opacity>0.01:
                self.bestiary_model.size=(w*.38,h*.62); self.bestiary_model.pos=(w*.07,h*.18)
                self.bestiary_title.size=(w*.47,h*.12); self.bestiary_title.pos=(w*.49,h*.70)
                self.bestiary_title.halign='left'
                self.bestiary_info.size=(w*.47,h*.48); self.bestiary_info.pos=(w*.49,h*.20)
                self.bestiary_info.halign='left'; self.bestiary_info.valign='top'
                self.bestiary_info.font_size=max(12,unit*.023); self.bestiary_info.text_size=self.bestiary_info.size
            else:
                self.bestiary_model.size=(0,0)
                self.bestiary_title.size=(w*.78,h*.10); self.bestiary_title.pos=(w*.11,h*.84); self.bestiary_title.halign='center'
                self.bestiary_info.size=(w*.78,h*.25); self.bestiary_info.pos=(w*.11,h*.12)
                self.bestiary_info.halign='center'; self.bestiary_info.valign='middle'
                self.bestiary_info.font_size=max(13,unit*.026); self.bestiary_info.text_size=self.bestiary_info.size
            bw=w*.198; bh=h*.112
            for i,b in enumerate(self.bestiary_portraits):
                col=i%4; row=i//4
                b.size=(bw,bh); b.pos=(w*.055+col*(bw+w*.035),h*.70-row*(bh+h*.035))
            self.bestiary_back.size=(w*.20,btn*.58); self.bestiary_back.pos=(w*.77,h*.12)
            self.bestiary_book_back.size=(w*.25,btn*.58); self.bestiary_book_back.pos=(w*.375,h*.035)
            self.bestiary_prev.size=(w*.17,btn*.58); self.bestiary_prev.pos=(w*.06,h*.035)
            self.bestiary_next.size=(w*.17,btn*.58); self.bestiary_next.pos=(w*.77,h*.035)
        self.settings_label.size=(w*.43,h*.30); self.settings_label.pos=(w*.51,h*.43); self.settings_label.font_size=max(13,unit*.026); self.settings_label.text_size=self.settings_label.size
        self.settings_brightness_title.size=(w*.34,h*.055); self.settings_brightness_title.pos=(w*.55,h*.32); self.settings_brightness_title.font_size=max(12,unit*.023); self.settings_brightness_title.text_size=self.settings_brightness_title.size
        self.settings_brightness.size=(w*.30,h*.055); self.settings_brightness.pos=(w*.57,h*.25)
        self.settings_brightness_value.size=(w*.08,h*.055); self.settings_brightness_value.pos=(w*.86,h*.25); self.settings_brightness_value.font_size=max(11,unit*.022); self.settings_brightness_value.text_size=self.settings_brightness_value.size
        # Keep every settings action in a dedicated left column, clear of the
        # gameplay controls shown in the right half during layout editing.
        settings_x=w*.07; settings_w=w*.36
        self.settings_back.size=(settings_w*.72,menu_h); self.settings_back.pos=(settings_x,h*.055)
        self.settings_difficulty.size=(settings_w,menu_h); self.settings_difficulty.pos=(settings_x,h*.68)
        self.settings_hardcore.size=(settings_w,menu_h); self.settings_hardcore.pos=(settings_x,h*.58)
        self.settings_music.size=(settings_w,menu_h); self.settings_music.pos=(settings_x,h*.48)
        self.settings_sfx.size=(settings_w,menu_h); self.settings_sfx.pos=(settings_x,h*.38)
        self.settings_edit_controls.size=(settings_w,menu_h); self.settings_edit_controls.pos=(settings_x,h*.28)
        self.settings_layout_reset.size=(settings_w*.72,menu_h*.85); self.settings_layout_reset.pos=(settings_x+settings_w*.14,h*.18)
        self.settings_brightness_title.pos=(w*.55,h*.255)
        self.settings_brightness.pos=(w*.57,h*.17)
        self.settings_brightness_value.pos=(w*.86,h*.17)
        self.settings_back.pos=(settings_x,h*.055)
        self.menu_shade.pos=self.pos; self.menu_shade.size=self.size
        self.slot_title.size=(w*.72,h*.14); self.slot_title.pos=(w*.14,h*.78); self.slot_title.font_size=max(13,unit*.027); self.slot_title.text_size=self.slot_title.size
        slot_w=w*.285; slot_h=max(30,min(menu_h*.90,h*.085)); gap_x=w*.025; gap_y=slot_h*.18
        grid_w=slot_w*3+gap_x*2; start_x=(w-grid_w)*.5; top_y=h*.66
        for i,b in enumerate(self.slot_buttons):
            col=i%3; row=i//3
            b.size=(slot_w,slot_h); b.pos=(start_x+col*(slot_w+gap_x),top_y-row*(slot_h+gap_y))
        self.slot_back.size=(w*.22,menu_h*.82); self.slot_back.pos=(w*.39,h*.055)
        self.setup_title.size=(w*.72,h*.18); self.setup_title.pos=(w*.14,h*.66); self.setup_title.font_size=max(14,unit*.03); self.setup_title.text_size=self.setup_title.size
        for widget, yy in ((self.setup_difficulty,.49),(self.setup_hardcore,.37),(self.setup_start,.23),(self.setup_back,.10)):
            widget.size=(w*.42,menu_h); widget.pos=(w*.29,h*yy)
        # Multiplayer screens use dedicated rows/columns instead of stacking
        # every control around the same center point (which caused overlaps).
        self.net_title.size=(w*.72,h*.13)
        self.net_title.font_size=max(12,unit*.027)
        self.net_title.text_size=self.net_title.size
        self.net_status.size=(w*.82,h*.065)
        self.net_status.font_size=max(9,unit*.018)
        self.net_status.text_size=self.net_status.size
        field_w=min(w*.68,unit*.78)
        field_h=max(34,min(unit*.075,h*.085))
        self.nick_input.size=(field_w,field_h)
        self.ip_input.size=(field_w,field_h)
        self.join_ip_btn.size=(field_w,field_h*.88)
        self.net_back.size=(w*.20,menu_h*.72)
        self.lobby_title.size=(w*.82,h*.58); self.lobby_title.pos=(w*.09,h*.25); self.lobby_title.font_size=max(13,unit*.029); self.lobby_title.text_size=self.lobby_title.size
        if self.menu_screen=='rooms':
            self.net_title.pos=(w*.14,h*.78)
            self.net_back.pos=(w*.025,h*.91); self.net_back.size=(w*.34,menu_h*.72)
            self.room_search_again.size=(w*.34,menu_h*.72); self.room_search_again.pos=(w*.635,h*.91)
            self.ip_input.pos=((w-field_w)*.5,h*.68)
            self.nick_input.pos=((w-field_w)*.5,h*.58)
            self.join_ip_btn.pos=((w-field_w)*.5,h*.48)
            self.net_status.pos=(w*.09,h*.025)
            room_h=max(27,min(menu_h*.62,h*.060))
            room_gap=room_h*1.10
            for i,b in enumerate(self.room_buttons):
                b.size=(w*.76,room_h); b.pos=(w*.12,h*.38-i*room_gap)
        else:
            self.net_title.pos=(w*.14,h*.81)
            self.net_back.pos=(w*.04,h*.035)
            self.ip_input.pos=((w-field_w)*.5,h*.68)
            self.nick_input.pos=((w-field_w)*.5,h*.56)
            self.join_ip_btn.pos=((w-field_w)*.5,h*.44)
            # Four large actions in a 2x2 grid, with clear spacing.
            action_w=w*.39; action_h=max(32,min(menu_h*.82,h*.09))
            action_x=(w-action_w*2-w*.035)*.5
            for i,b in enumerate(self.net_buttons):
                col=i%2; row=i//2
                b.size=(action_w,action_h)
                b.pos=(action_x+col*(action_w+w*.035),h*.27-row*(action_h*1.22))
            self.net_status.pos=(w*.09,h*.035)
        toggle_size=max(48,min(w*.105,h*.095))
        self.sandbox_toggle.size=(toggle_size,toggle_size); self.sandbox_toggle.pos=(w-toggle_size-w*.018,h-toggle_size-h*.018)
        panel_w=min(w*.82,unit*1.18); panel_h=min(h*.84,unit*1.25)
        self.sandbox_panel.pos=((w-panel_w)*.5,(h-panel_h)*.5)
        # A closed transparent panel must not retain a large touch-collision
        # rectangle. Restore its real bounds only while the toolbox is open.
        self.sandbox_panel.size=(panel_w,panel_h) if self.sandbox_menu_open else (0,0)
        self.sandbox_title.size=(panel_w*.72,panel_h*.09); self.sandbox_title.pos=(self.sandbox_panel.x+panel_w*.14,self.sandbox_panel.y+panel_h*.87); self.sandbox_title.font_size=max(13,unit*.027)
        tab_w=panel_w*.145; tab_h=panel_h*.075; tab_gap=panel_w*.012
        for i,b in enumerate(self.sandbox_tabs):
            b.size=(tab_w,tab_h); b.pos=(self.sandbox_panel.x+panel_w*.025+i*(tab_w+tab_gap),self.sandbox_panel.y+panel_h*.78)
        cols=3; gap=panel_w*.018; item_w=(panel_w*.95-gap*(cols-1))/cols; item_h=min(panel_h*.13,h*.105)
        for i,b in enumerate(self.sandbox_items):
            row=i//cols; col=i%cols
            # Three tidy rows; leave a dedicated bottom strip for paging/close/exit.
            b.size=(item_w,item_h); b.pos=(self.sandbox_panel.x+panel_w*.025+col*(item_w+gap),self.sandbox_panel.y+panel_h*.64-row*(panel_h*.17))
        self.sandbox_prev.size=(panel_w*.10,panel_h*.065); self.sandbox_prev.pos=(self.sandbox_panel.x+panel_w*.025,self.sandbox_panel.y+panel_h*.025)
        self.sandbox_next.size=(panel_w*.10,panel_h*.065); self.sandbox_next.pos=(self.sandbox_panel.x+panel_w*.875,self.sandbox_panel.y+panel_h*.025)
        self.sandbox_close.size=(panel_w*.25,panel_h*.075); self.sandbox_close.pos=(self.sandbox_panel.x+panel_w*.20,self.sandbox_panel.y+panel_h*.025)
        self.sandbox_exit.size=(panel_w*.32,panel_h*.075); self.sandbox_exit.pos=(self.sandbox_panel.x+panel_w*.55,self.sandbox_panel.y+panel_h*.025)
    def sync(self,dt):
        g=self.game
        if g.dead and g.hardcore and not self._hardcore_death_handled:
            self._hardcore_death_handled=True
            try:
                if g.save_path:
                    for doomed in (g.save_path, g.save_path+'.tmp'):
                        if os.path.exists(doomed): os.remove(doomed)
                    # If Android/file permissions prevent unlinking, empty the slot file.
                    if os.path.exists(g.save_path):
                        with open(g.save_path,'w',encoding='utf-8') as empty_file: empty_file.write('')
            except Exception:
                logging.exception('Could not delete hardcore save slot')
            g.save_enabled=False; g.dead=False; g.won=False; g.say('HARDCORE DEATH — SAVE DELETED')
            self.open_menu()
            self.menu_title.text='HARDCORE RUN ENDED'
            self.menu_subtitle.text='Your save slot was deleted.'
            return
        service=self.room_service
        if self.menu_active:
            self.audio.change_music('menu')
        elif any(e.get('kind') in ('boss','mini_boss') for e in g.enemies):
            self.audio.change_music('boss')
        else:
            self.audio.change_music('level')
        if self.menu_active and self.menu_screen != self._last_menu_screen:
            self._last_menu_screen=self.menu_screen
            menu_items=[self.menu_title,self.menu_subtitle,*self.gears,*self.menu_buttons,self.settings_label,self.settings_brightness_title,self.settings_brightness,self.settings_brightness_value,self.settings_back,self.settings_difficulty,self.settings_hardcore,self.settings_music,self.settings_sfx,self.settings_edit_controls,self.settings_layout_reset,self.setup_title,self.setup_difficulty,self.setup_hardcore,self.setup_start,self.setup_back,self.slot_title,*self.slot_buttons,self.slot_back,self.net_title,self.net_status,self.nick_input,self.ip_input,self.join_ip_btn,*self.net_buttons,self.net_back,self.room_search_again,self.lobby_title,*self.room_buttons]
            for item in menu_items:
                target=float(item.opacity)
                Animation.cancel_all(item,'opacity')
                if target>0.01:
                    item.opacity=0
                    Animation(opacity=target,duration=.24,t='out_quad').start(item)
        if hasattr(self, 'player_name_tag'):
            if service.net_role in ('host','client') and not self.menu_active:
                scale=self.game.scale()
                px=self.game.x+(self.game.px-self.game.camera)*scale
                py=self.game.y+(self.game.py+70)*scale
                self.player_name_tag.text=str(self.local_nick)[:16]
                tag_w=max(72,min(self.width*.24,150))
                self.player_name_tag.size=(tag_w,24)
                self.player_name_tag.pos=(px-tag_w*.5,py)
                self.player_name_tag.opacity=1
            else:
                self.player_name_tag.opacity=0
        if service.net_role=='client':
            service.send({'type':'input','seq':service.net_seq,'move':list(self.left.vector),
                          'aim':list(self.aim.vector),'jump':bool(g.move[1]>.5),
                          'attack':bool(g.hit_held),'fire':bool(g.fire_held),'auto_attack':bool(g.auto_attack_unlocked and g.auto_attack_enabled),'weapon':g.weapon})
            service.net_seq+=1
            state=service.latest_state
            if state and state.get('type')=='snapshot':
                # Keep the host as a separate actor; never overwrite the
                # client's locally controlled player coordinates with host data.
                self.remote_player=state.get('host') or None
                g.remote_player=self.remote_player
        elif service.net_role=='host':
            inp=service.peer_input
            if not isinstance(self.remote_player,dict):
                self.remote_player={'x':clamp(g.px-70,18,g.world_w-18),'y':g.py,
                                    'vx':0.0,'vy':0.0,'grounded':True,'facing':-1,
                                    'weapon':'sword','hp':100,'aim':[1,0]}
            remote=self.remote_player
            if inp:
                mv=inp.get('move',[0,0]); aim=inp.get('aim',[1,0])
                if isinstance(mv,list) and len(mv)==2:
                    move_x=clamp(float(mv[0]),-1.0,1.0)
                    remote['vx']=move_x*285.0
                    if abs(move_x)>.08: remote['facing']=1 if move_x>0 else -1
                else: move_x=0.0
                if isinstance(aim,list) and len(aim)==2: remote['aim']=aim
                remote['weapon']='bow' if inp.get('weapon')=='bow' else 'sword'
                remote['attack_cd']=max(0.0,remote.get('attack_cd',0.0)-dt)
                remote['fire_cd']=max(0.0,remote.get('fire_cd',0.0)-dt)
                if inp.get('jump') and remote.get('grounded',False):
                    remote['vy']=570.0; remote['grounded']=False
                auto_target=None
                if inp.get('auto_attack'):
                    auto_candidates=[]
                    for enemy in g.enemies:
                        dx=enemy['x']-remote['x']; dy=enemy['y']-(remote['y']+35)
                        distance=length(dx,dy)
                        limit=116 if remote['weapon']=='sword' else 900
                        if distance<=limit and (remote['weapon']!='sword' or abs(dy)<=100):
                            auto_candidates.append((distance,dx,dy,enemy))
                    if auto_candidates:auto_target=min(auto_candidates,key=lambda item:item[0])
                if (inp.get('attack') or (auto_target is not None and remote['weapon']=='sword')) and remote['weapon']=='sword' and remote['attack_cd']<=0:
                    if auto_target is not None and inp.get('auto_attack') and not inp.get('attack'):
                        target=auto_target[3]
                    else:
                        candidates=[e for e in g.enemies if length(e['x']-remote['x'],e['y']-remote['y'])<78]
                        target=min(candidates,key=lambda e:length(e['x']-remote['x'],e['y']-remote['y'])) if candidates else None
                    if target is not None:
                        target['hp']-=max(1,int(round(g.sword_damage*.65)))
                        target['flash']=.12
                        if target['hp']<=0:g.kill_enemy(target)
                    remote['attack_cd']=.78
                if (inp.get('fire') or (auto_target is not None and remote['weapon']=='bow')) and remote['weapon']=='bow' and remote['fire_cd']<=0 and g.ammo>0:
                    if auto_target is not None and inp.get('auto_attack') and not inp.get('fire'):
                        _,dx,dy,_=auto_target; ad=length(dx,dy) or 1.0; ax=dx/ad; ay=dy/ad
                    else:
                        ax,ay=remote.get('aim',[remote.get('facing',1),0])
                        ad=length(float(ax),float(ay)) or 1.0; ax=float(ax)/ad; ay=float(ay)/ad
                    g.ammo-=1
                    if len(g.projectiles)<40:
                        g.projectiles.append([remote['x']+ax*30,remote['y']+38+ay*12,
                                              ax*g.bow_speed*.9,ay*g.bow_speed*.9,1.5,.65])
                    remote['fire_cd']=1.35
            else:
                remote['vx']=0.0
            old_y=remote['y']; remote['x']=clamp(remote['x']+remote.get('vx',0.0)*dt,18,g.world_w-18)
            remote['vy']=remote.get('vy',0.0)-1050.0*dt
            remote['y']+=remote['vy']*dt; remote['grounded']=False
            if remote['vy']<=0:
                for plat in g.platforms:
                    top=plat[1]+plat[3]
                    if remote['x']+12>plat[0] and remote['x']-12<plat[0]+plat[2] and old_y>=top and remote['y']<=top:
                        remote['y']=top; remote['vy']=0.0; remote['grounded']=True; break
            if remote['y']<72:
                remote['y']=72.0; remote['vy']=0.0; remote['grounded']=True
            g.remote_player=remote
            self._net_tick+=dt
            if self._net_tick>=.05:
                self._net_tick=0.0
                host={'x':g.px,'y':g.py,'hp':g.health,'level':g.level,
                      'camera':g.camera,'facing':g.facing,'weapon':g.weapon}
                service.send({'type':'snapshot','seq':service.net_seq,'host':host,
                              'player':remote,'level':g.level})
                service.net_seq+=1
        else:
            g.remote_player=None
        if g.in_shop and not self._was_in_shop:
            self.shop_category='weapons'
        self._was_in_shop=g.in_shop
        if self.menu_active:
            self._set_sandbox_controls(False)
            g.menu_camera_t += dt
            max_cam=max(0.0,g.world_w-g.width/max(1.0,g.scale))
            # Slow cinematic sweep across the current level, then loop seamlessly.
            cycle=max(18.0, g.world_w/105.0)
            phase=(g.menu_camera_t % cycle)/cycle
            sweep=(1.0-math.cos(phase*2.0*math.pi))*0.5
            g.camera=max_cam*sweep
            return
        self._set_sandbox_controls(bool(g.sandbox_mode))
        g.move[0]=self.left.vector[0]
        g.move[1]=self.left.vector[1]
        # Save aim in player-local coordinates. When facing changes, mirror X
        # while preserving the exact vertical slope; releasing aim never resets it.
        if length(*self.aim.vector)>.14:
            vx,vy=self.aim.vector
            current=(round(vx,2),round(vy,2))
            # Update local aim only when the player actually moves the aim stick.
            # A facing change alone must not rewrite this stored angle.
            if current!=self.last_aim_input:
                g.aim_local=[vx*g.facing,vy]
                self.last_aim_input=current
        else:
            self.last_aim_input=None
        g.aim=[g.aim_local[0]*g.facing,g.aim_local[1]]
        dash_status='DASH READY' if g.dash_cd<=0 else f'DASH {g.dash_cd:.1f}s'
        hp_status='  [color=ff5555]LOW HEALTH![/color]' if g.health<=max(20,int(g.max_health*.25)) else ''
        streak_status=f'  [color=ffd36b]STREAK {g.combo_count}[/color]' if g.combo_count>=2 and g.combo_timer>0 else ''
        self.hud.text=(f"[b]ASHFALL[/b]  {g.level:03d}/150  {g.stage_name()} | {g.REGION_FEATURES.get(g.map_style, '')}   HP {g.health}/{g.max_health}   BANDAGES {g.medkits}   ARROWS {g.ammo}   {g.weapon.upper()}   {dash_status}" + hp_status + streak_status + (f"   CO-OP: {self.local_nick} + {service.peer_nick}" if service.net_role in ('host','client') else ''))
        mini=next((e for e in g.enemies if e['kind']=='mini_boss'),None)
        final=next((e for e in g.enemies if e['kind']=='boss'),None)
        # Keep boss vitality visible at all times; transient notifications
        # must not replace the boss health readout during an encounter.
        if final: self.notice.text=f"[b]FINAL BOSS: {final['hp']}/{final['max']} HP[/b]"
        elif mini: self.notice.text=f"[b]MINI-BOSS: {mini['hp']}/{mini['max']} HP[/b]"
        elif g.msg_t>0: self.notice.text=f"[b]{g.message}[/b]"
        elif not g.enemies: self.notice.text="[b]EXIT OPEN — REACH THE BEACON[/b]"
        else: self.notice.text=f"DEFEAT ALL HOSTILES: {len(g.enemies)} LEFT"
        self.bestiary_btn.opacity=0; self.bestiary_btn.disabled=True
        self.left.opacity=1; self.aim.opacity=0 if g.in_shop else 1
        if g.in_shop:self.aim.reset_touch()
        # Re-enable gameplay controls after the main menu has disabled them.
        # Visibility alone is not enough: GameActionButton checks `disabled`.
        self.jump.opacity=1; self.jump.disabled=False
        self.dash.opacity=0 if g.in_shop else 1; self.dash.disabled=g.in_shop
        self.med.opacity=0 if g.in_shop else 1; self.med.disabled=g.in_shop
        self.auto_btn.opacity=0 if g.in_shop else 1; self.auto_btn.disabled=g.in_shop
        self.auto_btn.locked=not g.auto_attack_unlocked
        self.auto_btn.fill=((.19,.20,.20,.96) if not g.auto_attack_unlocked else ((.13,.48,.29,.97) if g.auto_attack_enabled else (.39,.31,.16,.96)))
        self.auto_btn.draw()
        self.fire.opacity=1 if g.weapon=='bow' and not g.in_shop else 0
        self.fire.disabled=(g.weapon!='bow' or g.in_shop)
        self.hit.opacity=1 if g.weapon=='sword' and not g.in_shop else 0
        self.hit.disabled=(g.weapon!='sword' or g.in_shop)
        self.swap_btn.opacity=0 if g.in_shop else 1; self.swap_btn.disabled=g.in_shop
        self.objective.opacity=0 if g.in_shop or g.won else 1
        self.objective.text=("[b]PASSAGE REQUIREMENTS[/b]\n" + ("[color=75d99b]✓[/color] Defeat all monsters\n" if not g.enemies else f"[color=d98b70]•[/color] Defeat {len(g.enemies)} monsters\n") + ("[color=75d99b]✓[/color] Reach the green exit" if not g.enemies else "[color=d98b70]•[/color] Exit locked"))
        self.shop_title.opacity=1 if g.in_shop else 0
        self.shop_title.text=(f"[b]SAFE ROOM — MERCHANT[/b]\nScrap: {g.scrap}  |  HP: {g.health}/{g.max_health}\nDash: {g.dash_damage}  |  Armor: {g.armor_level}/5  |  Companions: {len(g.companions)}/8 (Lv {getattr(g,'companion_level',1)}/5)") if g.in_shop else ''
        for b in self.shop_category_buttons:
            b.opacity=1 if g.in_shop else 0; b.disabled=not g.in_shop
            b.fill=(.42,.34,.19,.99) if b.caption.lower()==self.shop_category else (.25,.29,.25,.98)
            b.draw()
        for b in self.shop_buttons:
            item=getattr(b,'shop_item',None)
            price=g.shop_price(item) if item else None
            labels={'sword':'SWORD DAMAGE +1','bow':'BOW DAMAGE +1','dash':'DASH POWER +1',
                'supercharge':'SUPER CHARGE','bandage':'BANDAGE +1','ammo':'ARROWS +24',
                'auto_attack':'AUTO ATTACK','max_hp':'MAX HP +20','armor':'ARMOR +1',
                'rest':'REST','companion':'RECRUIT COMPANION','companion_upgrade':'UPGRADE COMPANIONS'}
            if item=='rest': b.caption='REST  ·  FREE'
            elif item=='auto_attack' and g.auto_attack_unlocked: b.caption='AUTO ATTACK — OWNED'
            elif item=='supercharge' and g.supercharge_unlocked: b.caption='SUPER CHARGE — OWNED'
            elif item=='companion' and len(g.companions)>=8: b.caption='COMPANION LIMIT REACHED'
            elif item=='companion_upgrade' and getattr(g,'companion_level',1)>=5: b.caption='COMPANIONS MAX LEVEL'
            elif price is not None: b.caption=f"{labels[item]}  ·  {price}"
            b.lbl.text=b.caption
            if b.caption.startswith('AUTO ATTACK'):
                b.caption='AUTO ATTACK — OWNED' if g.auto_attack_unlocked else 'AUTO ATTACK  ·  300'
                b.lbl.text=b.caption
                if g.auto_attack_unlocked:b.disabled=True
            if b.shop_category=='companions':
                if b.caption.startswith('UPGRADE COMPANIONS'):
                    b.caption=f'UPGRADE COMPANIONS  ·  {35+max(0,getattr(g,"companion_level",1)-1)*25}'
                b.lbl.text=b.caption
                if b.caption.startswith('RECRUIT COMPANION') and len(g.companions)>=8:
                    b.caption='COMPANION LIMIT REACHED'; b.lbl.text=b.caption
            visible=g.in_shop and b.shop_category==self.shop_category
            b.opacity=1 if visible else 0; b.disabled=not visible
            if b.caption.startswith('SUPER CHARGE') and g.supercharge_unlocked:
                b.caption='SUPER CHARGE — OWNED'
                b.lbl.text=b.caption
                b.disabled=True
        for b in self.shop_nav_buttons:
            b.opacity=1 if g.in_shop else 0; b.disabled=not g.in_shop
        self.swap_btn.opacity=0 if g.in_shop else 1; self.swap_btn.disabled=g.in_shop
        self.hud.opacity=0 if (g.in_shop or g.menu_preview) else 1; self.notice.opacity=0 if g.in_shop else 1
        self.restart.opacity=1 if g.dead or g.won else 0;self.restart.disabled=not (g.dead or g.won)
        self.pause_btn.opacity=0 if g.in_shop or g.dead or g.won else 1; self.pause_btn.disabled=self.pause_btn.opacity==0
        if self.menu_active:
            if self.controls_edit_mode:
                self.left.opacity=0; self.aim.opacity=0
                for b in (self.jump,self.hit,self.dash,self.swap_btn):
                    b.opacity=1; b.disabled=True
                self.fire.opacity=0; self.fire.disabled=True
            else:
                self.left.opacity=0; self.aim.opacity=0
                for b in (self.jump,self.hit,self.fire,self.dash,self.med,self.auto_btn,self.swap_btn,self.pause_btn):
                    b.opacity=0; b.disabled=True
        if g.won:self.restart.lbl.text='PLAY AGAIN'



def validate_campaign_catalogue():
    """Fast deterministic data-integrity checks; safe to run on desktop/Pydroid."""
    assert len(GameView.LEVEL_ENEMY_ROSTERS) == 150
    assert all(len(r) == 3 and len(set(r)) == 3 for r in GameView.LEVEL_ENEMY_ROSTERS)
    flat=[name for roster in GameView.LEVEL_ENEMY_ROSTERS for name in roster]
    assert len(flat) == 450 and len(set(flat)) == 450
    assert set(flat).issubset(GameView.REGION_ENEMY_DATA)
    assert all(GameView.region_index(level)==(level-1)//10 for level in range(1,151))
    return {'levels':150,'ordinary_species':len(flat),'species_per_level':3,'final_boss_level':150}

class AshfallApp(App):
    def build(self):
        Window.clearcolor=(.01,.015,.02,1)
        # Start safely in app storage. Once Android grants shared-storage access,
        # move the slots to /storage/emulated/0/ASHFALL/saves.
        save_path=os.path.join(self.user_data_dir,'ashfall_progress.json')
        self.root=AshfallRoot(save_path=save_path)
        try:
            from android.permissions import request_permissions, Permission
            request_permissions([Permission.READ_EXTERNAL_STORAGE,Permission.WRITE_EXTERNAL_STORAGE],
                                self._storage_permission_result)
        except Exception:
            self._switch_to_shared_saves()
        return self.root

    def _storage_permission_result(self, permissions, grants):
        # Permission callbacks can run while Android is still returning to the app.
        Clock.schedule_once(lambda dt:self._switch_to_shared_saves(),0.5)

    def _switch_to_shared_saves(self):
        if not self.root:return
        save_dir=shared_save_directory(self)
        private=os.path.abspath(self.user_data_dir)
        if os.path.abspath(save_dir).startswith(private):
            self.root.storage_notice='Private fallback: Android did not grant shared-folder access.'
            return
        try:
            os.makedirs(save_dir,exist_ok=True)
            new_slots=[os.path.join(save_dir,f'ashfall_slot_{i}.json') for i in range(1,16)]
            # Preserve public saves; copy app-private and legacy files only into empty slots.
            for old_path,new_path in zip(self.root.slot_paths,new_slots):
                if os.path.isfile(old_path) and not os.path.exists(new_path):
                    shutil.copy2(old_path,new_path)
            self.root._import_legacy_save_files(new_slots)
            self.root.slot_paths=new_slots
            self.root.base_save_path=os.path.join(save_dir,'ashfall_progress.json')
            self.root.game.save_path=new_slots[self.root.selected_slot-1]
            self.root.storage_notice='Shared saves: '+save_dir
            logging.info('SHARED_SAVE_DIRECTORY %s',save_dir)
        except Exception:
            logging.exception('SHARED_SAVE_SWITCH_FAILED')
            self.root.storage_notice='Could not access shared saves; using app storage.'

if __name__=='__main__': AshfallApp().run()
