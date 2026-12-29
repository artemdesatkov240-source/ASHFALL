# -*- coding: utf-8 -*-
"""ASHFALL: THE LAST CHAMBER — side-view action platformer for Kivy/Pydroid 3."""
import math, random, json, os, sys, logging, traceback, faulthandler, socket, threading, time
from kivy.app import App
from kivy.clock import Clock
from kivy.graphics import Color, Rectangle, Ellipse, Line, RoundedRectangle, PushMatrix, PopMatrix, Rotate
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.widget import Widget
from kivy.uix.label import Label
from kivy.uix.slider import Slider
from kivy.uix.textinput import TextInput
from kivy.core.window import Window
from kivy.logger import Logger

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
        dx,dy=t.x-self.center_x,t.y-self.center_y; lim=min(self.size)*.31; d=length(dx,dy)
        if d>lim: dx*=lim/d; dy*=lim/d
        self.vector=[dx/max(1,lim),dy/max(1,lim)]; self.draw()
    def on_touch_down(self,t):
        # Invisible joysticks must never steal touches from visible controls.
        if self.opacity <= 0.01:
            return False
        if self.collide_point(*t.pos) and self.touch_uid is None:
            self.touch_uid=t.uid; t.grab(self); self._set(t); return True
        return super().on_touch_down(t)
    def on_touch_move(self,t):
        if t.uid==self.touch_uid and t.grab_current is self: self._set(t); return True
        return super().on_touch_move(t)
    def on_touch_up(self,t):
        if t.uid==self.touch_uid and t.grab_current is self:
            t.ungrab(self); self.touch_uid=None; self.vector=[0.,0.]; self.draw(); return True
        return super().on_touch_up(t)


class GameActionButton(Widget):
    def __init__(self, caption, callback, color, hold=False, icon_only=False, icon_text=None, **kw):
        kw.setdefault('size_hint',(None,None)); super().__init__(**kw)
        self.caption=caption; self.callback=callback; self.fill=color; self.hold=hold; self.icon_only=icon_only; self.icon_text=icon_text; self.touch_uid=None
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
            Color(*self.fill); Ellipse(pos=self.pos,size=self.size)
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
    def on_touch_up(self,t):
        if t.uid==self.touch_uid and t.grab_current is self:
            t.ungrab(self); self.touch_uid=None
            if self.caption == 'SWAP':
                logging.info('SWAP_TOUCH_UP inside=%s pos=%s', self.collide_point(*t.pos), t.pos)
                for handler in logging.getLogger().handlers: handler.flush()
            if self.hold:self.callback(False)
            elif self.collide_point(*t.pos):self.callback()
            return True
        return super().on_touch_up(t)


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
        self.peer = None; self.peer_lock = threading.Lock(); self.net_role = None
        self.latest_state = None; self.peer_input = {}; self.net_seq = 0
        self.peer_nick = 'PLAYER 2'; self.lobby_ready = False; self.remote_mode = 'campaign'

    @staticmethod
    def local_ip(target='8.8.8.8'):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect((target, 80))
            return sock.getsockname()[0]
        except Exception:
            return '127.0.0.1'
        finally:
            sock.close()

    def _status(self, message):
        if self.on_status:
            Clock.schedule_once(lambda _dt, m=message: self.on_status(m), 0)

    def start_host(self, mode, room_name='ASHFALL ROOM', nick='HOST'):
        self.stop()
        self.stop_event = threading.Event()
        self.hosting = True
        self.mode = mode
        self.room_name = room_name
        self.local_nick = str(nick)[:16] or 'HOST'
        self.udp_thread = threading.Thread(target=self._host_discovery_loop, daemon=True)
        self.tcp_thread = threading.Thread(target=self._host_lobby_loop, daemon=True)
        self.udp_thread.start(); self.tcp_thread.start()
        self._status('ROOM CREATED — WAITING FOR PLAYER')

    def _host_discovery_loop(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(('', self.DISCOVERY_PORT))
            sock.settimeout(.5)
            while not self.stop_event.is_set():
                try:
                    data, addr = sock.recvfrom(1024)
                    if data.startswith(b'ASHFALL_FIND'):
                        ip = self.local_ip(addr[0])
                        packet = {'name': self.room_name, 'mode': self.mode,
                                  'players': 1, 'max_players': 2,
                                  'ip': ip, 'port': self.LOBBY_PORT,
                                  'stamp': int(time.time())}
                        sock.sendto(json.dumps(packet).encode('utf-8'), addr)
                except socket.timeout:
                    continue
                except OSError:
                    break
        except OSError as exc:
            self._status('LAN DISCOVERY ERROR: ' + str(exc))
        finally:
            sock.close()

    def _host_lobby_loop(self):
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server.bind(('', self.LOBBY_PORT)); server.listen(1); server.settimeout(.5)
            while not self.stop_event.is_set():
                try:
                    conn, addr = server.accept()
                    with self.peer_lock:
                        if self.peer is not None:
                            conn.close(); continue
                        self.peer = conn
                    conn.settimeout(.5)
                    self.net_role = 'host'
                    conn.sendall((json.dumps({'type':'welcome','protocol':2,'mode':self.mode,'nick':'HOST'})+'\n').encode())
                    self._status('PLAYER CONNECTED — CHECKING PLAYER...')
                    threading.Thread(target=self._peer_reader,args=(conn,),daemon=True).start()
                except socket.timeout: continue
                except OSError: break
        except OSError as exc: self._status('LOBBY ERROR: '+str(exc))
        finally:
            server.close()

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
                if self.peer is conn: self.peer=None
            try: conn.close()
            except Exception: pass
            self._status('PLAYER DISCONNECTED')

    def send(self, payload):
        raw=(json.dumps(payload,separators=(',',':'))+'\n').encode('utf-8')
        with self.peer_lock: conn=self.peer
        if conn is None: return False
        try: conn.sendall(raw); return True
        except OSError:
            with self.peer_lock:
                if self.peer is conn: self.peer=None
            return False

    def search(self, duration=4.0):
        self.stop_event.set()
        self.stop_event = threading.Event()
        self.hosting = False
        threading.Thread(target=self._search_loop, args=(duration,), daemon=True).start()

    def _search_loop(self, duration):
        found = {}
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.settimeout(.35)
            sock.sendto(b'ASHFALL_FIND', ('255.255.255.255', self.DISCOVERY_PORT))
            end = time.time() + duration
            while time.time() < end and not self.stop_event.is_set():
                try:
                    data, addr = sock.recvfrom(2048)
                    room = json.loads(data.decode('utf-8'))
                    if room.get('ip') and room.get('port'):
                        found[room['ip'] + ':' + str(room['port'])] = room
                except socket.timeout:
                    continue
                except Exception:
                    continue
        except OSError as exc:
            self._status('SEARCH ERROR: ' + str(exc))
        finally:
            sock.close()
        self.rooms = found
        if self.on_rooms:
            Clock.schedule_once(lambda _dt, rooms=list(found.values()): self.on_rooms(rooms), 0)

    def join(self, room, nick='PLAYER 2'):
        def worker():
            try:
                sock=socket.create_connection((room['ip'],int(room['port'])),timeout=4.0)
                sock.settimeout(.5)
                with self.peer_lock: self.peer=sock
                self.net_role='client'; self.lobby_ready=False
                sock.sendall((json.dumps({'type':'hello','nick':str(nick)[:16]})+'\n').encode('utf-8'))
                self._status('CONNECTED — WAITING IN SAFE LOBBY')
                threading.Thread(target=self._peer_reader,args=(sock,),daemon=True).start()
            except Exception as exc: self._status('COULD NOT JOIN ROOM: '+str(exc))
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
        if peer:
            try: peer.shutdown(socket.SHUT_RDWR)
            except Exception: pass
            try: peer.close()
            except Exception: pass
        self.net_role=None; self.latest_state=None; self.peer_input={}; self.lobby_ready=False


class GameView(Widget):
    def __init__(self, save_path=None, **kw):
        super().__init__(**kw)
        self.save_path=save_path; self.save_enabled=False; self.paused=True; self.sandbox_mode=False; self.sandbox_invincible=False
        self.level=1; self.max_levels=26; self.max_health=100; self.health=100; self.armor_level=0; self.dash_damage=3; self.supercharge_unlocked=False; self.bow_charge_t=0.0; self.bow_charge_fired=False; self.medkits=2; self.ammo=40; self.scrap=0; self.kills=0
        self.weapon='sword'; self.sword_damage=2; self.bow_damage=2; self.bow_speed=820
        self.boss_warnings=[]; self.boss_strikes=[]
        self.dead=False; self.won=False; self.in_shop=False; self.final_shop_battle=False; self.merchant_return_t=0.; self.merchant_returned=False; self.med_use_t=0.; self.fire_held=False; self.hit_held=False
        self.move=[0.,0.]; self.aim=[1.,0.]; self.aim_local=[1.,0.]; self.facing=1
        self.px=100.; self.py=72.; self.vx=0.; self.vy=0.; self.grounded=False; self.jump_latched=False
        self.camera=0.; self.dash_cd=0.; self.dash_t=0.; self.dash_serial=0; self.dash_dir=1; self.attack_cd=0.; self.fire_cd=0.; self.invuln=0.
        self.message='CLEAR THE CHAMBER'; self.msg_t=3.; self.world_time=0.; self.swing_t=0.; self.projectiles=[]; self.enemy_projectiles=[]; self.enemies=[]; self.pickups=[]
        self.platforms=[]; self.world_w=2600.; self.make_level()
        Clock.schedule_interval(self.update,1/30)
        # Rendering is deliberately capped separately from simulation. Rebuilding
        # the full Kivy canvas at 60 FPS overloaded some Android/Pydroid devices.
        Clock.schedule_interval(self.render_frame,1/24)
    def say(self,s): self.message=s; self.msg_t=2.0
    def add_scrap(self, amount):
        self.scrap=min(300, self.scrap+max(0,int(amount)))
    def stage_name(self, level=None):
        lv=self.level if level is None else level
        if lv>=26: return 'BOSS ARENA'
        return ['SURFACE','DARK FOREST','UNDERGROUND','WASTELAND','CURSED FORTRESS'][min(4,(lv-1)//5)]
    def make_level(self):
        self.map_style=min(4,(self.level-1)//5)
        self.stage=self.map_style
        if self.level>=26:
            # The final encounter takes place inside the player's familiar shop,
            # now wrecked by the boss. It is a combat arena, not a safe room.
            self.final_shop_battle=True; self.in_shop=False
            self.world_w=1800
            self.platforms=[(0,0,self.world_w,72)]
            self.px=130; self.py=72; self.vx=self.vy=0; self.camera=0
            self.enemies=[]; self.pickups=[]; self.projectiles=[]; self.enemy_projectiles=[]; self.boss_warnings=[]; self.boss_strikes=[]
            self.enemies.append({'x':1450.,'y':72.,'vx':0.,'vy':0.,'grounded':True,
                'jump_cd':1.0,'hp':220,'max':220,'kind':'boss','speed':105,'damage':25,
                'cool':1.0,'shot_cd':1.8,'special_cd':3.0,'dir':-1,'flash':0,'dash_tag':-1,'boss_id':5,'phase2':False,'storm_left':0,'storm_timer':0.0})
            self.merchant_return_t=3.4; self.merchant_returned=False
            self.exit_x=self.world_w+500
            self.say('LEVEL 26 — THE SHOP IS IN RUINS! THE MERCHANT LEFT FOR SUPPLIES...')
            self.save_progress()
            return
        self.final_shop_battle=False
        self.world_w=2500+min(900,self.level*18)
        # Every five levels the entire region changes.
        self.platforms=[(0,0,self.world_w,72)]
        self.platforms += [(360,190,190,24),(700,280,210,24),(1040,190,190,24),
                           (1390,300,220,24),(1740,205,190,24),(2110,285,220,24)]
        self.px=110; self.py=72; self.vx=self.vy=0; self.camera=0
        self.enemies=[]; self.pickups=[]; self.projectiles=[]; self.enemy_projectiles=[]; self.boss_warnings=[]; self.boss_strikes=[]
        stage=self.stage
        count=5+min(11,self.level//2)+stage
        if stage==0: roster=['drifter','drifter','shiver']
        elif stage==1: roster=['drifter','shiver','bowtorn','bowtorn']
        elif stage==2: roster=['shiver','bowtorn','deep_drifter','deep_drifter']
        elif stage==3: roster=['bowtorn','deep_drifter','nightmare','deep_drifter']
        else: roster=['deep_drifter','nightmare','bowtorn','nightmare']
        for i in range(count):
            ex=random.uniform(420,self.world_w-260)
            kind=random.choice(roster)
            ey=72
            if kind=='bowtorn':
                firing_platforms=[p for p in self.platforms[1:] if p[2]>=150]
                if firing_platforms:
                    plat=random.choice(firing_platforms)
                    ex=random.uniform(plat[0]+28,plat[0]+plat[2]-28)
                    ey=plat[1]+24
            stats={'drifter':(3,62,12),'shiver':(3,132,14),'bowtorn':(4,48,15),
                   'deep_drifter':(7,42,21),'nightmare':(6,165,23)}
            hp,speed,damage=stats[kind]
            hp += self.level//5
            speed += stage*7
            damage += stage*3
            self.enemies.append({'x':ex,'y':ey,'vx':0.0,'vy':0.0,'grounded':True,
                                 'jump_cd':random.uniform(.2,1.0),'hp':hp,'max':hp,
                                 'kind':kind,'speed':speed,'damage':damage,
                                 'cool':random.random()*1.5,'shot_cd':1.0+random.random()*1.5,
                                 'special_cd':2.0+random.random()*2.0,
                                 'dir':random.choice([-1,1]),'flash':0,'dash_tag':-1})
        # Every fifth level ends with a distinct mini-boss guarding the exit.
        if self.level % 5 == 0:
            mini_hp=38 + stage*15 + self.level
            mini_x=self.world_w-390
            self.enemies.append({'x':mini_x,'y':72.,'vx':0.,'vy':0.,'grounded':True,
                'jump_cd':.8,'hp':mini_hp,'max':mini_hp,'kind':'mini_boss',
                'speed':58+stage*9,'damage':16+stage*3,'cool':1.0,
                'shot_cd':2.4,'special_cd':3.2,'dir':-1,'flash':0,'dash_tag':-1,'boss_id':stage,'phase2':False,'storm_left':0,'storm_timer':0.0})
            self.say('WARNING — MINI-BOSS APPROACHING!')
        for _ in range(8+stage*2):
            self.pickups.append({'x':random.uniform(250,self.world_w-150),'y':124,'kind':random.choice(['ammo','med','scrap','scrap','relic'])})
        self.exit_x=self.world_w-110
        if self.level % 5 == 0:
            self.say('LEVEL %02d — %s | MINI-BOSS!'%(self.level,self.stage_name()))
        else:
            self.say('LEVEL %02d — %s'%(self.level,self.stage_name()))
        self.save_progress()
    def save_progress(self):
        if not self.save_enabled or not self.save_path:return
        data={'level':int(self.level),'health':int(self.health),'medkits':int(self.medkits),'ammo':int(self.ammo),
              'scrap':int(self.scrap),'weapon':self.weapon,'sword_damage':int(self.sword_damage),
              'bow_damage':int(self.bow_damage),'bow_speed':float(self.bow_speed),'max_health':int(self.max_health),'armor_level':int(self.armor_level),'dash_damage':int(self.dash_damage),'supercharge_unlocked':bool(self.supercharge_unlocked),'in_shop':bool(self.in_shop)}
        try:
            os.makedirs(os.path.dirname(self.save_path),exist_ok=True)
            tmp=self.save_path+'.tmp'
            with open(tmp,'w',encoding='utf-8') as f: json.dump(data,f)
            os.replace(tmp,self.save_path)
        except Exception as exc:
            self.say('SAVE FAILED')
    def load_progress(self):
        if not self.save_path:return False
        try:
            with open(self.save_path,'r',encoding='utf-8') as f:data=json.load(f)
            self.level=max(1,min(26,int(data.get('level',1))))
            self.max_health=max(100,min(200,int(data.get('max_health',100))))
            self.health=max(1,min(self.max_health,int(data.get('health',100))))
            self.armor_level=max(0,min(5,int(data.get('armor_level',0))))
            self.dash_damage=max(3,min(12,int(data.get('dash_damage',3))))
            self.supercharge_unlocked=bool(data.get('supercharge_unlocked',False))
            self.medkits=max(0,int(data.get('medkits',2))); self.ammo=max(0,int(data.get('ammo',40)))
            self.scrap=max(0,min(300,int(data.get('scrap',0))))
            self.weapon=data.get('weapon','sword') if data.get('weapon') in ('sword','bow') else 'sword'
            self.sword_damage=max(2,int(data.get('sword_damage',2)))
            self.bow_damage=max(2,int(data.get('bow_damage',2))); self.bow_speed=max(820,float(data.get('bow_speed',820)))
            was_shop=bool(data.get('in_shop',False))
            self.make_level()
            if was_shop and self.level<26:self.enter_shop()
            return True
        except FileNotFoundError:return False
        except Exception:
            self.say('SAVE COULD NOT BE LOADED'); return False
    def reset_run(self):
        self.level=1; self.max_health=100; self.health=100; self.armor_level=0; self.dash_damage=3; self.supercharge_unlocked=False; self.bow_charge_t=0.0; self.bow_charge_fired=False; self.medkits=2; self.ammo=40; self.scrap=0; self.kills=0
        self.weapon='sword'; self.sword_damage=2; self.bow_damage=2; self.bow_speed=820
        self.dead=False; self.won=False; self.in_shop=False; self.final_shop_battle=False
        self.merchant_returned=False; self.merchant_return_t=0; self.med_use_t=0
        self.fire_held=False; self.hit_held=False; self.bow_charge_t=0.0; self.bow_charge_fired=False; self.make_level(); self.save_progress()
    def start_sandbox(self):
        self.sandbox_mode=True; self.sandbox_invincible=False; self.save_enabled=False
        self.paused=False; self.dead=False; self.won=False; self.in_shop=False
        self.level=1; self.max_health=100; self.health=100; self.armor_level=0
        self.dash_damage=3; self.supercharge_unlocked=False; self.medkits=2; self.ammo=40
        self.scrap=0; self.sword_damage=2; self.bow_damage=2; self.bow_speed=820
        self.weapon='sword'; self.make_level(); self.enemies=[]; self.pickups=[]
        self.exit_x=self.world_w+10000; self.say('SANDBOX — EXPERIMENT FREELY')

    def spawn_sandbox_enemy(self, kind):
        if not self.sandbox_mode:return
        stats={'drifter':(3,62,12),'shiver':(3,132,14),'bowtorn':(4,48,15),
               'deep_drifter':(7,42,21),'nightmare':(6,165,23),
               'mini_boss':(65,65,20),'boss':(220,105,25)}
        hp,speed,damage=stats.get(kind,stats['drifter'])
        x=clamp(self.px+random.choice([-1,1])*random.randint(220,380),80,self.world_w-80)
        enemy={'x':float(x),'y':72.0,'vx':0.0,'vy':0.0,'grounded':True,
               'jump_cd':.8,'hp':hp,'max':hp,'kind':kind,'speed':speed,
               'damage':damage,'cool':.5,'shot_cd':1.4,'special_cd':2.0,
               'dir':1 if self.px>x else -1,'flash':0,'dash_tag':-1,
               'boss_id':self.stage,'phase2':False,'storm_left':0,'storm_timer':0.0}
        self.enemies.append(enemy); self.say(kind.upper().replace('_',' ')+' SPAWNED')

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
        hit=False
        for e in self.enemies:
            dx,dy=e['x']-self.px,e['y']-(self.py+35); dd=length(dx,dy)
            projection=dx*ax+dy*ay; side=abs(dx*ay-dy*ax)
            if dd<118 and projection>-8 and side<62:
                e['hp']-=self.sword_damage; e['flash']=.15; hit=True
                if e['hp']<=0:self.kill_enemy(e)
        self.say('HIT' if hit else 'SWING')
    def shoot(self, supercharge=False):
        if (self.fire_cd>0 and not supercharge) or self.dead:return
        if self.ammo<=0:self.say('OUT OF AMMO'); self.fire_cd=.25; return
        ax,ay=self.aim; d=length(ax,ay)
        if d<.18: ax,ay=self.facing,0
        else: ax,ay=ax/d,ay/d
        self.ammo-=1; self.fire_cd=.55 if supercharge else .34
        multiplier=5.0 if supercharge else 1.0
        if len(self.projectiles) < 40:
            self.projectiles.append([self.px+ax*30,self.py+38+ay*12,ax*self.bow_speed*(.88 if supercharge else 1.0),ay*self.bow_speed*(.88 if supercharge else 1.0),1.8 if supercharge else 1.5,multiplier])
        if supercharge:self.say('SUPER CHARGED SHOT! ×5 DAMAGE')
    def kill_enemy(self,e):
        if e not in self.enemies:return
        self.enemies.remove(e); self.kills+=1
        if e['kind']=='boss':
            if self.sandbox_mode:
                self.say('SANDBOX BOSS DEFEATED — SPAWN ANOTHER ANYTIME'); return
            self.won=True; self.say('THE ANCIENT HAS FALLEN — ASHFALL CLEARED'); return
        if e['kind']=='mini_boss':
            bonus=12 + self.stage*3
            self.add_scrap(bonus)
            self.say(f'MINI-BOSS DEFEATED — +{bonus} SCRAP')
        else:
            self.add_scrap(3 if e['kind'] in ('deep_drifter','nightmare') else 2)
        drop=random.random()
        loot='scrap' if drop<.48 else 'ammo' if drop<.70 else 'med' if drop<.88 else 'relic'
        self.pickups.append({'x':e['x'],'y':124,'kind':loot})
    def shop_buy(self, item):
        if not self.in_shop:return
        prices={'sword':12,'bow':12,'dash':14,'supercharge':24,'max_hp':18,'armor':20,'bandage':6,'ammo':4}
        if item=='rest':
            self.rest_shop(); return
        if item=='supercharge' and self.supercharge_unlocked:
            self.say('SUPER CHARGE ALREADY UNLOCKED'); return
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
        if item=='sword': self.sword_damage+=1; self.say('SWORD DAMAGE +1')
        elif item=='bow': self.bow_damage+=1; self.bow_speed+=45; self.say('BOW DAMAGE +1')
        elif item=='dash': self.dash_damage+=1; self.say(f'DASH POWER +1 — {self.dash_damage}')
        elif item=='supercharge': self.supercharge_unlocked=True; self.say('SUPER CHARGE UNLOCKED — HOLD BOW 2 SEC')
        elif item=='max_hp':
            self.max_health=min(200,self.max_health+20); self.health=min(self.max_health,self.health+20); self.say(f'MAX HEALTH {self.max_health}')
        elif item=='armor': self.armor_level+=1; self.say(f'ARMOR LEVEL {self.armor_level} — DAMAGE REDUCED')
        elif item=='bandage': self.medkits+=1; self.say('BANDAGE +1')
        elif item=='ammo': self.ammo+=24; self.say('ARROWS +24')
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
        self.grounded=True; self.camera=0.0
        self.enemies=[]; self.pickups=[]
        self.projectiles=[]; self.enemy_projectiles=[]
        self.exit_x=self.world_w+500
        self.say('SAFE ROOM — WALK TO THE MERCHANT')
        self.save_progress()

    def rest_shop(self):
        if self.in_shop and not self.dead:
            self.health=self.max_health
            self.med_use_t=0.0
            self.say('RESTED — HEALTH FULL')
            self.save_progress()

    def leave_shop(self):
        if not self.in_shop:return
        self.in_shop=False
        self.level+=1
        self.health=min(self.max_health,self.health+10); self.ammo+=8
        self.make_level(); self.save_progress()
    def use_med(self):
        if self.med_use_t>0:
            self.say('BANDAGE ALREADY IN USE'); return
        if self.medkits>0 and self.health<self.max_health and not self.dead:
            self.medkits-=1; self.med_use_t=5.0; self.say('BANDAGING — 5 SECONDS')
        else:self.say('NO BANDAGE' if self.medkits<=0 else 'HEALTH FULL')
    def dash(self):
        if self.dash_cd<=0 and not self.dead and not self.in_shop:
            direction=self.move[0] if abs(self.move[0])>.15 else self.facing
            self.facing=1 if direction>0 else -1
            self.dash_dir=self.facing
            self.dash_serial=getattr(self,'dash_serial',0)+1
            self.vx=direction*760; self.dash_t=.22; self.dash_cd=1.15
            self.invuln=max(self.invuln,.28)
    def update(self,dt):
        dt=min(dt,.04)
        if self.dead or self.won or self.paused:return
        self.world_time+=dt; self.swing_t=max(0,self.swing_t-dt); self.msg_t=max(0,self.msg_t-dt); self.attack_cd=max(0,self.attack_cd-dt); self.fire_cd=max(0,self.fire_cd-dt)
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
        if self.dash_t<=0:
            self.vx=self.move[0]*245
        old_y=self.py; self.vy-=1050*dt
        self.px=clamp(self.px+self.vx*dt,20,self.world_w-20)
        self.py+=self.vy*dt; self.grounded=False
        if self.vy<=0:
            for x,y,w,h in self.platforms:
                # Platform tuples store the lower-left corner and full height.
                # The walkable surface is therefore y + h (72 px for the floor).
                top=y+h
                if self.px+18>x and self.px-18<x+w and old_y>=top and self.py<=top:
                    self.py=top; self.vy=0; self.grounded=True
        if self.py< -100:self.damage_player(100)
        if self.move[1]>.45 and not self.jump_latched and self.grounded:
            self.vy=650; self.grounded=False; self.jump_latched=True
        if self.move[1]<=.25:self.jump_latched=False
        if not self.in_shop:
            if self.fire_held and self.weapon=='bow' and self.supercharge_unlocked and not self.bow_charge_fired:
                self.bow_charge_t=min(2.0,self.bow_charge_t+dt)
                if self.bow_charge_t>=2.0:
                    self.shoot(supercharge=True); self.bow_charge_fired=True
            elif self.fire_held and self.weapon=='bow' and not self.supercharge_unlocked:
                self.shoot()
            if self.hit_held and self.attack_cd<=0:self.melee()
        for e in self.enemies[:]:
            kind=e['kind']
            enemy_h=116 if kind=='boss' else (78 if kind=='mini_boss' else (56 if kind in ('deep_drifter','nightmare') else 48))
            enemy_w=92 if kind=='boss' else (66 if kind=='mini_boss' else (42 if kind in ('deep_drifter','nightmare') else 34))
            e['cool']=max(0,e['cool']-dt); e['flash']=max(0,e['flash']-dt)
            e['shot_cd']=max(0,e['shot_cd']-dt)
            e['special_cd']=max(0,e['special_cd']-dt)
            e['jump_cd']=max(0,e.get('jump_cd',0)-dt)
            if kind in ('mini_boss','boss') and not e.get('phase2',False) and e['hp']<=e['max']*.5:
                e['phase2']=True; e['special_cd']=1.0
                self.say('BOSS ENRAGED — UNIQUE ATTACKS UNLEASHED!')

            # Shared platform physics: enemies fall off ledges, land on every
            # platform, and use the same bottom-coordinate convention as player.
            old_ey=e['y']
            e['vy']=e.get('vy',0.0)-1050*dt
            e['y']+=e['vy']*dt
            e['grounded']=False
            if e['vy']<=0:
                for px0,py0,pw0,ph0 in self.platforms:
                    top=py0+ph0
                    if e['x']+enemy_w*.42>px0 and e['x']-enemy_w*.42<px0+pw0 and old_ey>=top and e['y']<=top:
                        e['y']=top; e['vy']=0.0; e['grounded']=True
            if e['y'] < -120:
                e['y']=72; e['vy']=0.0; e['grounded']=True

            dx=self.px-e['x']
            dy=self.py-e['y']
            center_d=length(dx,dy)
            e['dir']=1 if dx>0 else -1

            # All creatures can jump toward a player on a higher ledge.
            # Jump cooldown prevents jittering while still allowing pursuit.
            if e['grounded'] and e['jump_cd']<=0 and abs(dx)<650 and dy>58:
                e['vy']=610 if kind not in ('deep_drifter',) else 570
                e['grounded']=False
                e['jump_cd']=1.05 if kind=='nightmare' else 1.35

            if kind in ('boss','mini_boss'):
                if center_d>(115 if kind=='boss' else 88):
                    e['x']+=e['dir']*e['speed']*dt
                if e['shot_cd']<=0 and center_d<(900 if kind=='boss' else 680):
                    sx=e['x']+e['dir']*42; sy=e['y']+65
                    shot_speed=330 if kind=='boss' else 285
                    vx=dx/max(1,center_d)*shot_speed; vy=(dy+25)/max(1,center_d)*shot_speed
                    self.enemy_projectiles.append([sx,sy,vx,vy,3.0])
                    e['shot_cd']=2.1 if kind=='boss' else 2.8
                if e['special_cd']<=0 and center_d<(520 if kind=='boss' else 390) and not e.get('phase2',False):
                    e['x']+=e['dir']*min(190,max(0,abs(dx)-45))
                    e['special_cd']=4.0 if kind=='boss' else 4.8
                if e.get('phase2',False) and e['special_cd']<=0:
                    boss_id=e.get('boss_id',5)
                    if boss_id==0:
                        # First regional boss: single lightning or a five-bolt storm.
                        if random.random()<.48:
                            self.boss_warnings.append({'x':self.px,'timer':1.0,'kind':'lightning','radius':48,'damage':24})
                            e['special_cd']=5.0
                        else:
                            self.boss_warnings.append({'x':self.px,'timer':1.0,'kind':'lightning','radius':48,'damage':22})
                            e['storm_left']=4; e['storm_timer']=.5; e['special_cd']=8.0
                    elif boss_id==1:
                        # Frost boss: three delayed ice eruptions.
                        for ox in (-95,0,95): self.boss_warnings.append({'x':clamp(self.px+ox,35,self.world_w-35),'timer':1.15,'kind':'ice','radius':48,'damage':19})
                        e['special_cd']=6.2
                    elif boss_id==2:
                        # Deep boss: two ground ruptures sweep across the player's lane.
                        for ox in (-115,115): self.boss_warnings.append({'x':clamp(self.px+ox,35,self.world_w-35),'timer':.95,'kind':'quake','radius':72,'damage':23})
                        e['special_cd']=6.0
                    elif boss_id==3:
                        # Wasteland boss: three falling meteor impact zones.
                        for ox in (-135,0,135): self.boss_warnings.append({'x':clamp(self.px+ox+random.uniform(-25,25),35,self.world_w-35),'timer':1.25,'kind':'meteor','radius':56,'damage':22})
                        e['special_cd']=6.5
                    else:
                        # Fortress boss: a large shadow burst around the marked point.
                        self.boss_warnings.append({'x':self.px,'timer':1.05,'kind':'shadow','radius':135,'damage':29})
                        e['special_cd']=5.8
                if e.get('phase2',False) and e.get('storm_left',0)>0:
                    e['storm_timer']-=dt
                    if e['storm_timer']<=0:
                        self.boss_warnings.append({'x':self.px,'timer':1.0,'kind':'lightning','radius':48,'damage':22})
                        e['storm_left']-=1; e['storm_timer']=.5
                reach=78 if kind=='boss' else 62
            elif kind=='bowtorn':
                # Ranged enemy maintains a lane, but retreats on the same
                # physically simulated ground and jumps up to follow the player.
                if center_d<205: e['x']-=e['dir']*e['speed']*.75*dt
                elif center_d>430 and center_d<650: e['x']+=e['dir']*e['speed']*.45*dt
                if center_d<720 and e['shot_cd']<=0:
                    sx=e['x']+e['dir']*22; sy=e['y']+34
                    vx=dx/max(1,center_d)*390; vy=dy/max(1,center_d)*390
                    self.enemy_projectiles.append([sx,sy,vx,vy,2.4])
                    e['shot_cd']=2.0 if self.level<4 else 1.55
            elif center_d<720:
                speed=e['speed']
                if kind=='nightmare' and e['special_cd']<=0 and abs(dx)>100:
                    e['x']+=e['dir']*min(105,abs(dx)-55)
                    e['special_cd']=3.2
                else:
                    e['x']+=e['dir']*speed*dt

            e['x']=clamp(e['x'],enemy_w*.5,self.world_w-enemy_w*.5)
            reach=88 if kind=='boss' else (62 if kind=='mini_boss' else (54 if kind in ('deep_drifter','nightmare') else 44))
            vertical_overlap=abs((self.py+24.5)-(e['y']+enemy_h*.5)) < (49+enemy_h)*.5-5
            if abs(dx)<reach and vertical_overlap and e['cool']<=0:
                self.damage_player(e['damage']); e['cool']=1.05 if kind=='deep_drifter' else .78
            # Sword dash is a forward body-check. Each enemy can be hit once per dash.
            if (not self.in_shop and self.weapon=='sword' and self.dash_t>0
                    and e.get('dash_tag')!=self.dash_serial
                    and abs(e['x']-self.px)<58 and vertical_overlap
                    and (e['x']-self.px)*self.dash_dir>-12):
                e['hp']-=self.dash_damage
                e['flash']=.20; e['dash_tag']=self.dash_serial
                if e['hp']<=0:
                    self.kill_enemy(e)
        for warning in self.boss_warnings[:]:
            warning['timer']-=dt
            if warning['timer']<=0:
                if abs(self.px-warning['x'])<=warning['radius'] and (warning['kind']=='lightning' or self.py<145):
                    self.damage_player(warning['damage'])
                self.boss_strikes.append({'x':warning['x'],'kind':warning['kind'],'timer':.28,'radius':warning['radius']})
                self.boss_warnings.remove(warning)
        for strike in self.boss_strikes[:]:
            strike['timer']-=dt
            if strike['timer']<=0:self.boss_strikes.remove(strike)
        for p in self.enemy_projectiles[:]:
            p[0]+=p[2]*dt; p[1]+=p[3]*dt; p[4]-=dt
            if length(p[0]-self.px,p[1]-(self.py+24))<27:
                self.damage_player(13); self.enemy_projectiles.remove(p)
            elif p[4]<=0 or p[0]<0 or p[0]>self.world_w:
                self.enemy_projectiles.remove(p)
        for p in self.projectiles[:]:
            p[0]+=p[2]*dt; p[1]+=p[3]*dt; p[4]-=dt
            removed=False
            for e in self.enemies[:]:
                if length(p[0]-e['x'],p[1]-(e['y']+30))<32:
                    # The bow is a ranged weapon: full damage against ranged targets
                    # at distance, reduced damage up close and against melee hunters.
                    target_distance=length(e['x']-self.px,e['y']-self.py)
                    melee_kinds={'drifter','shiver','deep_drifter','nightmare','mini_boss','boss'}
                    enemy_kind=e.get('kind','drifter')
                    damage_scale=1.0 if (len(p)>5 and p[5]>1.0) else (0.50 if (target_distance<270 or enemy_kind in melee_kinds) else 1.0)
                    dealt=max(1,round(self.bow_damage*damage_scale*(p[5] if len(p)>5 else 1.0)))
                    e['hp']-=dealt; e['flash']=.12; removed=True
                    if e['hp']<=0:self.kill_enemy(e)
                    break
            if removed or p[4]<=0 or p[0]<0 or p[0]>self.world_w:self.projectiles.remove(p)
        for item in self.pickups[:]:
            if length(self.px-item['x'],(self.py+24)-item['y'])<52:
                if item['kind']=='ammo':self.ammo+=16; self.say('ARROWS +16')
                elif item['kind']=='med':self.medkits+=1; self.say('BANDAGE +1')
                elif item['kind']=='relic':
                    gained=min(9,300-self.scrap); self.add_scrap(9)
                    self.say(f'ANCIENT RELIC +{gained} SCRAP' if gained else 'SCRAP LIMIT REACHED')
                else:
                    gained=min(5,300-self.scrap); self.add_scrap(5)
                    self.say(f'SCRAP +{gained}' if gained else 'SCRAP LIMIT REACHED')
                self.pickups.remove(item)
        if not self.sandbox_mode and not self.in_shop and not self.enemies and self.px>self.exit_x-90:
            self.enter_shop()
        self.camera=clamp(self.px-self.width/(2*max(1,self.scale)),0,max(0,self.world_w-self.width/max(1,self.scale)))
    def render_frame(self, dt):
        # Do not keep redrawing the hidden game behind the main menu/pause screen.
        if not self.paused and self.width >= 2 and self.height >= 2:
            self.draw_scene()
    @property
    def scale(self):return min(self.width/1000 if self.width else 1,self.height/560 if self.height else 1)
    def draw_scene(self):
        if self.width<2 or self.height<2:return
        s=self.scale; cam=self.camera; self.canvas.clear()
        palettes=[
            ((.055,.105,.075,1),(.24,.27,.19,1),(.48,.43,.27,1),(.35,.52,.20,.20)), # surface
            ((.018,.055,.035,1),(.12,.20,.13,1),(.28,.39,.22,1),(.12,.42,.18,.22)), # dark forest
            ((.025,.025,.035,1),(.19,.17,.16,1),(.42,.34,.24,1),(.48,.20,.08,.20)), # underground
            ((.075,.035,.018,1),(.25,.15,.10,1),(.55,.30,.15,1),(.75,.28,.08,.22)), # wasteland
            ((.025,.012,.04,1),(.16,.11,.21,1),(.39,.25,.46,1),(.55,.12,.65,.24)) # cursed fortress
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
            if self.map_style==0:  # grassy surface: rolling hills and trees
                for i in range(8):
                    bx=self.x+i*180*s-(cam*.12%(180*s))
                    Color(.10,.22,.12,.75); Ellipse(pos=(bx-65*s,self.y+115*s),size=(190*s,100*s))
                    Color(.16,.29,.13,.95); Rectangle(pos=(bx+22*s,self.y+105*s),size=(18*s,100*s))
                    Color(.13,.34,.16,.95); Ellipse(pos=(bx-8*s,self.y+165*s),size=(78*s,88*s))
                    Color(.20,.42,.18,.90); Ellipse(pos=(bx+5*s,self.y+205*s),size=(52*s,55*s))
            elif self.map_style==1:  # dark forest: dense crooked trees
                for i in range(9):
                    bx=self.x+i*150*s-(cam*.16%(150*s))
                    Color(.045,.12,.065,.95); Line(points=[bx,self.y+100*s,bx+8*s,self.y+260*s,bx-15*s,self.y+300*s],width=10*s)
                    Color(.08,.24,.11,.85); Line(points=[bx+6*s,self.y+190*s,bx-42*s,self.y+235*s,bx-55*s,self.y+225*s],width=6*s)
                    Line(points=[bx+7*s,self.y+220*s,bx+48*s,self.y+270*s,bx+61*s,self.y+260*s],width=6*s)
            elif self.map_style==2:  # underground caverns
                for i in range(8):
                    bx=self.x+i*145*s-(cam*.2%(145*s))
                    Color(.30,.17,.09,.65); Line(points=[bx,self.y+100*s,bx+8*s,self.y+210*s,bx+45*s,self.y+175*s],width=6*s)
            elif self.map_style==3:  # wasteland
                for i in range(9):
                    bx=self.x+i*130*s-(cam*.18%(130*s))
                    Color(.12,.34,.19,.55); Line(points=[bx,self.y+95*s,bx+25*s,self.y+190*s,bx+55*s,self.y+220*s],width=4*s)
            else:  # cursed fortress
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
            # Bronze braziers along the continuous floor.
            for tx in (260,820,1420,2020):
                bx=self.x+(tx-cam)*s
                if self.x-30*s<bx<self.right+30*s:
                    Color(.30,.16,.06,.9); Rectangle(pos=(bx-4*s,self.y+100*s),size=(8*s,30*s))
                    Color(.95,.39,.10,.75); Ellipse(pos=(bx-10*s,self.y+128*s),size=(20*s,28*s))
                    Color(.95,.55,.18,.12); Ellipse(pos=(bx-26*s,self.y+118*s),size=(52*s,60*s))
            # exit beacon
            ex=self.x+(self.exit_x-cam)*s
            Color(.1,.8,.42,.18); Ellipse(pos=(ex-35*s,self.y+70*s),size=(70*s,110*s))
            Color(.25,.95,.55,1); Line(points=[ex,self.y+72*s,ex,self.y+185*s],width=3*s)
            # Pickups: floating, glowing models with larger silhouettes for mobile screens.
            bob=math.sin(self.world_time*3.0)*3*s
            for item in self.pickups:
                sx=self.x+(item['x']-cam)*s; sy=self.y+item['y']*s+bob
                kind=item['kind']
                Color(.98,.72,.28,.18); Ellipse(pos=(sx-19*s,sy-19*s),size=(38*s,38*s))
                Color(.01,.015,.018,.55); Ellipse(pos=(sx-13*s,self.y+(item['y']-8)*s),size=(26*s,7*s))
                if kind=='ammo':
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
            # Distinct silhouettes and palettes for the Vintage Story-inspired creatures.
            for e in self.enemies:
                sx=self.x+(e['x']-cam)*s; sy=self.y+e['y']*s
                kind=e['kind']
                if e['flash']>0: Color(1,.55,.35,1)
                elif kind=='shiver': Color(.30,.48,.53,1)
                elif kind=='bowtorn': Color(.42,.34,.25,1)
                elif kind=='deep_drifter': Color(.27,.20,.18,1)
                elif kind=='nightmare': Color(.25,.10,.29,1)
                elif kind=='mini_boss': Color(.34,.18,.12,1)
                else: Color(.43,.25,.20,1)
                bw,bh=(92,116) if kind=='boss' else ((66,78) if kind=='mini_boss' else ((42,56) if kind in ('deep_drifter','nightmare') else (34,48)))
                RoundedRectangle(pos=(sx-bw*.5*s,sy),size=(bw*s,bh*s),radius=[7*s])
                # Ragged shoulders, hoods and creature-specific details.
                if kind=='boss':
                    # Large eldritch creature silhouette; final model can be tuned to the exact VS boss reference.
                    Color(.035,.018,.055,1); Ellipse(pos=(sx-48*s,sy+bh*s-44*s),size=(96*s,58*s))
                    Color(.20,.08,.24,1); Line(points=[sx-32*s,sy+bh*s-18*s,sx-58*s,sy+bh*s+30*s,sx-18*s,sy+bh*s+12*s],width=8*s)
                    Line(points=[sx+32*s,sy+bh*s-18*s,sx+58*s,sy+bh*s+30*s,sx+18*s,sy+bh*s+12*s],width=8*s)
                    Color(.95,.12,.38,1); Ellipse(pos=(sx-22*s,sy+72*s),size=(13*s,13*s)); Ellipse(pos=(sx+9*s,sy+72*s),size=(13*s,13*s))
                    Color(.55,.18,.68,1); Line(points=[sx-35*s,sy+42*s,sx-48*s,sy+4*s,sx-18*s,sy+15*s],width=6*s); Line(points=[sx+35*s,sy+42*s,sx+48*s,sy+4*s,sx+18*s,sy+15*s],width=6*s)
                elif kind=='mini_boss':
                    # Region mini-boss: heavy armored body, horns and glowing core.
                    Color(.12,.055,.045,1); Ellipse(pos=(sx-34*s,sy+bh*s-28*s),size=(68*s,38*s))
                    Color(.20,.11,.08,1); Line(points=[sx-22*s,sy+bh*s-8*s,sx-42*s,sy+bh*s+24*s,sx-10*s,sy+bh*s+9*s],width=7*s)
                    Line(points=[sx+22*s,sy+bh*s-8*s,sx+42*s,sy+bh*s+24*s,sx+10*s,sy+bh*s+9*s],width=7*s)
                    Color(.98,.34,.12,1); Ellipse(pos=(sx-15*s,sy+43*s),size=(11*s,11*s)); Ellipse(pos=(sx+4*s,sy+43*s),size=(11*s,11*s))
                    Color(.72,.36,.13,1); Line(points=[sx-19*s,sy+bh*s-7*s,sx-30*s,sy+bh*s+12*s,sx-9*s,sy+bh*s+3*s],width=4*s)
                    Line(points=[sx+19*s,sy+bh*s-7*s,sx+30*s,sy+bh*s+12*s,sx+9*s,sy+bh*s+3*s],width=4*s)
                elif kind=='bowtorn':
                    Color(.16,.12,.10,1); Ellipse(pos=(sx-13*s,sy+bh*s-12*s),size=(26*s,20*s))
                    Color(.72,.58,.35,1); Line(points=[sx+e['dir']*8*s,sy+18*s,sx+e['dir']*28*s,sy+43*s],width=2*s)
                    Line(points=[sx+e['dir']*28*s,sy+43*s,sx+e['dir']*8*s,sy+18*s],width=1.5*s)
                elif kind=='shiver':
                    Color(.70,.91,.96,1)
                    Line(points=[sx-10*s,sy+bh*s-4*s,sx-20*s,sy+bh*s+13*s,sx-5*s,sy+bh*s+6*s],width=3*s)
                    Line(points=[sx+10*s,sy+bh*s-4*s,sx+20*s,sy+bh*s+13*s,sx+5*s,sy+bh*s+6*s],width=3*s)
                    Color(.12,.82,.96,1); Ellipse(pos=(sx-10*s,sy+31*s),size=(7*s,7*s)); Ellipse(pos=(sx+3*s,sy+31*s),size=(7*s,7*s))
                elif kind=='deep_drifter':
                    Color(.12,.10,.09,1); Ellipse(pos=(sx-21*s,sy+bh*s-18*s),size=(42*s,24*s))
                    Color(.75,.35,.18,1); Ellipse(pos=(sx-11*s,sy+35*s),size=(7*s,7*s)); Ellipse(pos=(sx+5*s,sy+35*s),size=(7*s,7*s))
                    Color(.55,.22,.12,1); Line(points=[sx-17*s,sy+18*s,sx-27*s,sy+5*s,sx-13*s,sy+9*s],width=4*s); Line(points=[sx+17*s,sy+18*s,sx+27*s,sy+5*s,sx+13*s,sy+9*s],width=4*s)
                elif kind=='nightmare':
                    Color(.10,.035,.13,1)
                    Line(points=[sx-12*s,sy+bh*s-7*s,sx-23*s,sy+bh*s+13*s,sx-5*s,sy+bh*s+4*s],width=3*s)
                    Line(points=[sx+12*s,sy+bh*s-7*s,sx+23*s,sy+bh*s+13*s,sx+5*s,sy+bh*s+4*s],width=3*s)
                    Color(.95,.18,.42,1); Ellipse(pos=(sx-10*s,sy+36*s),size=(6*s,6*s)); Ellipse(pos=(sx+4*s,sy+36*s),size=(6*s,6*s))
                else:
                    Color(.16,.12,.10,1); Ellipse(pos=(sx-13*s,sy+bh*s-15*s),size=(26*s,18*s))
                    Color(.83,.56,.31,1); Ellipse(pos=(sx-9*s,sy+31*s),size=(6*s,6*s)); Ellipse(pos=(sx+3*s,sy+31*s),size=(6*s,6*s))
                Color(.08,.02,.02,1); Rectangle(pos=(sx-22*s,sy+bh*s+7*s),size=(44*s,4*s))
                Color(.85,.18,.12,1); Rectangle(pos=(sx-22*s,sy+bh*s+7*s),size=(44*s*max(0,e['hp']/e['max']),4*s))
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
                colors={'lightning':(1,.92,.28, pulse),'ice':(.25,.82,1,pulse),'quake':(1,.48,.12,pulse),'meteor':(1,.24,.08,pulse),'shadow':(.72,.20,.95,pulse)}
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
                    Color(1,.55,.18,alpha) if strike['kind'] in ('quake','meteor') else Color(.36,.72,1,alpha) if strike['kind']=='ice' else Color(.65,.20,.9,alpha)
                    Line(ellipse=(wx-strike['radius']*s,self.y+65*s,strike['radius']*2*s,32*s),width=5*s)
            # Bowtorn arrows / hostile projectiles.
            for p in self.enemy_projectiles:
                sx=self.x+(p[0]-cam)*s; sy=self.y+p[1]*s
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
                final_boss=next((e for e in self.enemies if e['kind']=='boss'),None)
                if final_boss:
                    bar_w=self.width*.50; bar_x=self.x+(self.width-bar_w)*.5; bar_y=self.top-91*s
                    Color(.035,.012,.025,.94); RoundedRectangle(pos=(bar_x,bar_y),size=(bar_w,14*s),radius=[5*s])
                    Color(.78,.06,.24,1); RoundedRectangle(pos=(bar_x+2*s,bar_y+2*s),size=((bar_w-4*s)*max(0,final_boss['hp']/final_boss['max']),10*s),radius=[4*s])
                    Color(.95,.72,.78,1); Line(rectangle=(bar_x,bar_y,bar_w,14*s),width=1.2*s)
            # HUD top
            Color(.015,.018,.02,.88); Rectangle(pos=(self.x,self.top-64*s),size=(self.width,64*s))
            hp_x=self.x+28*s; hp_y=self.top-48*s; hp_w=220*s; hp_h=18*s
            Color(.12,.025,.025,1); RoundedRectangle(pos=(hp_x,hp_y),size=(hp_w,hp_h),radius=[6*s])
            hp_color=(.18,.78,.34,1) if self.health>55 else ((.95,.62,.16,1) if self.health>25 else (.92,.16,.12,1))
            Color(*hp_color); RoundedRectangle(pos=(hp_x+3*s,hp_y+3*s),size=(max(0,(hp_w-6*s)*self.health/max(1,self.max_health)),hp_h-6*s),radius=[4*s])
            Color(.88,.82,.68,1); Line(rectangle=(hp_x,hp_y,hp_w,hp_h),width=1.7*s)
            if self.health<30:
                Color(.95,.12,.08,.18+.12*math.sin(self.world_time*7)); Line(rectangle=(hp_x-3*s,hp_y-3*s,hp_w+6*s,hp_h+6*s),width=2*s)
            # Scrap counter beside the HP bar; capped at 300.
            scrap_x=hp_x+hp_w+22*s; scrap_y=hp_y+hp_h*.5
            Color(.12,.085,.045,.94); RoundedRectangle(pos=(scrap_x,scrap_y-17*s),size=(112*s,34*s),radius=[7*s])
            Color(.78,.55,.23,1); Line(rectangle=(scrap_x,scrap_y-17*s,112*s,34*s),width=1.5*s)
            Color(.95,.73,.34,1); RoundedRectangle(pos=(scrap_x+8*s,scrap_y-8*s),size=(13*s,16*s),radius=[2*s])
            Color(.42,.27,.12,1); Line(rectangle=(scrap_x+8*s,scrap_y-8*s,13*s,16*s),width=1*s)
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
        super().__init__(**kw); self.base_save_path=save_path or os.path.join(os.getcwd(),'ashfall_progress.json')
        self.slot_paths=[os.path.join(os.path.dirname(self.base_save_path),f'ashfall_slot_{i}.json') for i in (1,2,3)]
        self.selected_slot=1; self.slot_action='continue'; self.menu_screen='main'
        legacy=self.base_save_path
        if os.path.exists(legacy) and not os.path.exists(self.slot_paths[0]):
            try: os.replace(legacy,self.slot_paths[0])
            except Exception: pass
        self.game=GameView(save_path=self.slot_paths[0],size_hint=(1,1)); self.add_widget(self.game)
        self.game.save_enabled=False
        self.menu_active=True; self.settings_open=False; self._was_in_shop=False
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
        for b in (self.move_left,self.move_right,self.jump,self.fire,self.hit,self.dash,self.med):
            self.add_widget(b);self.buttons.append(b)
        self.direction_buttons={-1:False,1:False}; self.last_aim_input=None
        self.swap_btn=GameActionButton('SWAP',self.swap_weapon,(.34,.29,.19,.97),icon_only=True)
        self.add_widget(self.swap_btn)
        self.shop_category='weapons'
        self.shop_category_buttons=[]
        for caption,category in [('WEAPONS','weapons'),('ABILITIES','abilities'),('HEALTH','health')]:
            b=GameActionButton(caption,lambda c=category:self.set_shop_category(c),(.25,.29,.25,.98))
            self.add_widget(b); self.shop_category_buttons.append(b)
        self.shop_buttons=[]
        shop_defs=[
            ('SWORD DAMAGE +1  ·  12','sword','weapons','S'),('BOW DAMAGE +1  ·  12','bow','weapons','B'),
            ('DASH POWER +1  ·  14','dash','abilities','D'),('SUPER CHARGE  ·  24','supercharge','abilities','×5'),
            ('BANDAGE +1  ·  6','bandage','abilities','+'),('ARROWS +24  ·  4','ammo','abilities','A'),
            ('MAX HP +20  ·  18','max_hp','health','HP'),('ARMOR +1  ·  20','armor','health','R'),
            ('REST  ·  FREE','rest','health','H')]
        for caption,item,category,ico in shop_defs:
            b=GameActionButton(caption,lambda it=item:self.game.shop_buy(it),(.30,.25,.16,.98),icon_text=ico)
            b.shop_category=category; self.add_widget(b); self.shop_buttons.append(b)
        self.shop_nav_buttons=[]
        for caption,callback in [('NEXT LEVEL',self.game.leave_shop),('EXIT TO MENU',self.exit_shop_to_menu)]:
            b=GameActionButton(caption,callback,(.24,.31,.25,.99)); self.add_widget(b); self.shop_nav_buttons.append(b)
        self.shop_title=Label(text='',markup=True,halign='center',valign='middle',size_hint=(None,None))
        self.add_widget(self.shop_title)
        self.objective=Label(text='',markup=True,halign='right',valign='top',size_hint=(None,None),color=(.92,.84,.65,1))
        self.add_widget(self.objective)
        self.hud=Label(text='',markup=True,halign='left',valign='middle',size_hint=(None,None));self.add_widget(self.hud)
        self.scrap_hud=Label(text='[b]SCRAP 0/300[/b]',markup=True,halign='center',valign='middle',size_hint=(None,None),color=(1,.88,.62,1)); self.add_widget(self.scrap_hud)
        self.notice=Label(text='',markup=True,halign='center',valign='middle',size_hint=(None,None));self.add_widget(self.notice)
        self.restart=GameActionButton('RESTART',self.restart_game,(.35,.12,.12,.97));self.add_widget(self.restart)
        self.pause_btn=GameActionButton('MENU',self.open_menu,(.18,.22,.20,.96)); self.add_widget(self.pause_btn)
        # Main menu: rotating gears on the left, navigation on the right.
        self.menu_title=Label(text='ASHFALL',bold=True,color=(.93,.79,.53,1),font_size='42sp',halign='left',valign='middle',size_hint=(None,None)); self.add_widget(self.menu_title)
        self.menu_subtitle=Label(text='THE LAST CHAMBER',bold=True,color=(.72,.68,.59,1),font_size='16sp',halign='left',valign='middle',size_hint=(None,None)); self.add_widget(self.menu_subtitle)
        self.gears=[GearWidget(size_hint=(None,None)),GearWidget(size_hint=(None,None),speed=-18)]
        for gear in self.gears:self.add_widget(gear)
        self.menu_buttons=[]
        for caption,callback in [('PLAY',self.show_continue_slots),('NEW GAME',self.show_new_slots),('SOLO SANDBOX',self.start_sandbox),('LOCAL MULTIPLAYER',self.show_network_menu),('SETTINGS',self.open_settings),('EXIT',self.exit_game)]:
            b=GameActionButton(caption,callback,(.20,.24,.21,.98)); self.add_widget(b); self.menu_buttons.append(b)
        self.settings_label=Label(
            text='CONTROLS\nMove: left joystick\nAim: right joystick\nCombat: sword / bow / dash / heal\nCampaign progress saves automatically',
            color=(1,.94,.82,1),halign='center',valign='middle',size_hint=(None,None))
        self.add_widget(self.settings_label)
        self.settings_brightness_title=Label(text='MENU BRIGHTNESS',bold=True,color=(1,.86,.61,1),halign='center',valign='middle',size_hint=(None,None))
        self.add_widget(self.settings_brightness_title)
        self.settings_brightness=Slider(min=0,max=100,value=72,step=1,size_hint=(None,None))
        self.settings_brightness.bind(value=self.set_menu_brightness)
        self.add_widget(self.settings_brightness)
        self.settings_brightness_value=Label(text='72%',color=(1,.94,.82,1),halign='center',valign='middle',size_hint=(None,None))
        self.add_widget(self.settings_brightness_value)
        self.settings_back=GameActionButton('BACK',self.close_settings,(.30,.25,.16,.98)); self.add_widget(self.settings_back)
        self.slot_title=Label(text='',markup=True,halign='center',valign='middle',size_hint=(None,None)); self.add_widget(self.slot_title)
        self.slot_buttons=[]
        for i in range(3):
            b=GameActionButton('SLOT '+str(i+1),lambda n=i+1:self.choose_slot(n),(.22,.31,.25,.98))
            self.add_widget(b); self.slot_buttons.append(b)
        self.slot_back=GameActionButton('BACK',self.show_main_menu,(.30,.25,.16,.98)); self.add_widget(self.slot_back)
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
        self.join_ip_btn=GameActionButton('JOIN BY IP',self.join_direct_ip,(.25,.34,.25,.98)); self.add_widget(self.join_ip_btn)
        self.net_buttons=[]
        for caption,cb in [('HOST CAMPAIGN',lambda:self.host_room('campaign')),('HOST SANDBOX',lambda:self.host_room('sandbox')),('FIND ROOMS',self.find_rooms),('BACK',self.show_main_menu)]:
            b=GameActionButton(caption,cb,(.22,.31,.25,.98)); self.add_widget(b); self.net_buttons.append(b)
        self.net_back=GameActionButton('BACK',self.show_network_menu,(.30,.25,.16,.98)); self.add_widget(self.net_back)
        self.lobby_title=Label(text='',markup=True,halign='center',valign='middle',size_hint=(None,None)); self.add_widget(self.lobby_title)
        self.sandbox_buttons=[]
        sandbox_defs=[('DRIFTER',lambda:self.game.spawn_sandbox_enemy('drifter')),('SHIVER',lambda:self.game.spawn_sandbox_enemy('shiver')),('BOWTORN',lambda:self.game.spawn_sandbox_enemy('bowtorn')),('DEEP',lambda:self.game.spawn_sandbox_enemy('deep_drifter')),('NIGHTMARE',lambda:self.game.spawn_sandbox_enemy('nightmare')),('MINI-BOSS',lambda:self.game.spawn_sandbox_enemy('mini_boss')),('BOSS',lambda:self.game.spawn_sandbox_enemy('boss')),('GIVE UPGRADES',self.game.sandbox_give_upgrades),('GOD MODE',self.toggle_sandbox_god),('CLEAR',self.game.sandbox_clear_enemies),('EXIT SANDBOX',self.exit_sandbox)]
        for caption,cb in sandbox_defs:
            b=GameActionButton(caption,cb,(.24,.29,.23,.98)); self.add_widget(b); self.sandbox_buttons.append(b)
        self.menu_shade=Widget(); self.add_widget(self.menu_shade)
        # Shade is drawn by its canvas and stays above the game but below menu widgets.
        with self.menu_shade.canvas:
            self.menu_shade_color=Color(.008,.012,.014,.43); self.menu_shade_rect=Rectangle(pos=self.pos,size=self.size)
        self.menu_shade.bind(pos=lambda *_:setattr(self.menu_shade_rect,'pos',self.menu_shade.pos),size=lambda *_:setattr(self.menu_shade_rect,'size',self.menu_shade.size))
        # Keep the shade behind the title, gears and buttons by moving it to the back.
        self.remove_widget(self.menu_shade); self.add_widget(self.menu_shade,index=11)
        Clock.schedule_interval(self.sync,1/30); self.bind(size=self.layout_controls,pos=self.layout_controls); self.layout_controls()
        self.set_menu_brightness(self.settings_brightness, self.settings_brightness.value)
        self.open_menu()
    def _update_ip_input_frame(self, *_):
        if hasattr(self, 'ip_input_bg'):
            self.ip_input_bg.pos=self.ip_input.pos; self.ip_input_bg.size=self.ip_input.size
            self.ip_input_border.rectangle=(self.ip_input.x,self.ip_input.y,self.ip_input.width,self.ip_input.height)

    def _hide_subscreens(self):
        self.slot_title.opacity=0; self.slot_back.opacity=0; self.slot_back.disabled=True
        for b in self.slot_buttons:b.opacity=0; b.disabled=True
        self.net_title.opacity=0; self.net_status.opacity=0
        self.nick_input.opacity=0; self.nick_input.disabled=True; self.ip_input.opacity=0; self.ip_input.disabled=True
        self.join_ip_btn.opacity=0; self.join_ip_btn.disabled=True; self.lobby_title.opacity=0
        for b in self.net_buttons:b.opacity=0; b.disabled=True
        self.net_back.opacity=0; self.net_back.disabled=True
        for b in self.room_buttons:
            b.opacity=0; b.disabled=True
        self.room_buttons=[]

    def show_main_menu(self):
        self.room_service.stop(); self.menu_screen='main'; self._hide_subscreens()
        self.menu_title.text='ASHFALL'; self.menu_subtitle.text='THE LAST CHAMBER'
        self.menu_subtitle.opacity=1
        for b in self.menu_buttons:b.opacity=1; b.disabled=False

    def _show_slot_screen(self, action):
        self.menu_screen='slots'; self.slot_action=action; self._hide_subscreens()
        self.menu_title.text='SELECT SAVE SLOT'; self.menu_subtitle.opacity=0
        for b in self.menu_buttons:b.opacity=0; b.disabled=True
        self.slot_title.text='Choose one of three independent saves.\n'+('Continue campaign' if action=='continue' else 'Start a fresh campaign in this slot')
        self.slot_title.opacity=1; self.slot_back.opacity=1; self.slot_back.disabled=False
        for i,b in enumerate(self.slot_buttons):
            path=self.slot_paths[i]; level=1; exists=os.path.exists(path)
            if exists:
                try:
                    with open(path,'r',encoding='utf-8') as f: level=int(json.load(f).get('level',1))
                except Exception: level=1
            b.caption=f'SLOT {i+1}  —  '+(f'LEVEL {level}' if exists else 'EMPTY')
            b.lbl.text=b.caption; b.opacity=1; b.disabled=False

    def show_continue_slots(self): self._show_slot_screen('continue')
    def show_new_slots(self): self._show_slot_screen('new')

    def choose_slot(self, number):
        self.selected_slot=number; self.game.save_path=self.slot_paths[number-1]
        self.game.sandbox_mode=False; self.game.sandbox_invincible=False; self.game.save_enabled=True
        if self.slot_action=='new':
            self.game.reset_run()
        else:
            loaded=self.game.load_progress()
            if not loaded:
                self.game.reset_run()
        self.play_game()

    def toggle_sandbox_god(self):
        self.game.sandbox_invincible=not self.game.sandbox_invincible
        self.game.say('GOD MODE ON' if self.game.sandbox_invincible else 'GOD MODE OFF')

    def start_sandbox(self):
        self.room_service.stop(); self._hide_subscreens()
        self.game.save_enabled=False; self.game.save_path=None
        self.game.start_sandbox(); self.menu_active=False; self.settings_open=False
        self.menu_shade.opacity=0; self.menu_title.opacity=0; self.menu_subtitle.opacity=0
        for b in self.menu_buttons:b.opacity=0; b.disabled=True
        for gear in self.gears:gear.opacity=0
        self._set_sandbox_controls(True); self.sync(0); self.game.draw_scene()

    def exit_sandbox(self):
        self._set_sandbox_controls(False); self.game.sandbox_mode=False
        self.game.paused=True; self.open_menu()

    def _set_sandbox_controls(self, visible):
        for b in self.sandbox_buttons:
            b.opacity=1 if visible else 0; b.disabled=not visible

    def show_network_menu(self):
        self.room_service.stop(); self.menu_screen='network'; self._hide_subscreens()
        for b in self.menu_buttons:b.opacity=0; b.disabled=True
        self.menu_title.text='LOCAL MULTIPLAYER'; self.menu_subtitle.opacity=0
        self.net_title.text='Choose your nickname, then host or join a room.\nFor direct join, enter the host IP below.'
        self.net_title.opacity=1; self.net_status.text='Choose your nickname before connecting.'; self.net_status.opacity=1
        self.nick_input.opacity=1; self.nick_input.disabled=False; self.ip_input.opacity=1; self.ip_input.disabled=False; self.join_ip_btn.opacity=1; self.join_ip_btn.disabled=False
        for b in self.net_buttons:b.opacity=1; b.disabled=False
        self.net_back.opacity=0; self.net_back.disabled=True

    def set_room_status(self, message):
        self.room_status=message
        if hasattr(self,'net_status') and self.menu_screen in ('network','rooms','lobby'):
            self.net_status.text=message; self.net_status.opacity=1
        if message.startswith('PLAYER_READY:') or message.startswith('MATCH_READY:'):
            self.lobby_title.text='[b]PLAYER CONNECTED[/b]\n'+message.split(':',1)[1]+'\n\nStarting co-op match...'
            Clock.schedule_once(lambda _dt:self._start_network_match(),.35)

    def host_room(self, mode):
        nick=(self.nick_input.text.strip() or 'HOST')[:16]
        self.local_nick=nick; self.network_match_started=False
        self.room_mode=mode; self.menu_screen='lobby'; self._hide_subscreens()
        ip=self.room_service.local_ip()
        self.lobby_title.text='[b]SAFE LOBBY[/b]\nWaiting for player 2...\n\nHOST: '+nick+'\nSHARE IP: '+ip+'\nPORT: 38572\n\nNo monsters. The match starts when the second player joins.'
        self.lobby_title.opacity=1; self.net_status.text='WAITING FOR PLAYER 2'; self.net_status.opacity=1
        self.room_service.start_host(mode, 'ASHFALL '+mode.upper(), nick)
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
        self.net_title.text='SEARCHING LOCAL WI-FI FOR ASHFALL ROOMS...'
        self.net_title.opacity=1; self.net_status.text='Searching for 4 seconds...'; self.net_status.opacity=1
        # Keep direct-IP join available on the room-search screen as well.
        self.ip_input.opacity=1; self.ip_input.disabled=False
        self.join_ip_btn.opacity=1; self.join_ip_btn.disabled=False
        self.net_back.opacity=1; self.net_back.disabled=False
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
            b=GameActionButton(label,lambda r=room:self.join_room(r),(.22,.31,.25,.98))
            self.add_widget(b); self.room_buttons.append(b)
        self.set_room_status(f'{len(rooms)} room(s) found. Select one to connect to its lobby.')
        self.layout_controls()

    def join_room(self, room):
        nick=(self.nick_input.text.strip() or 'PLAYER 2')[:16]
        self._begin_join(room,nick)

    def open_menu(self):
        self._set_sandbox_controls(False); self.room_service.stop(); self.network_match_started=False; self.menu_screen='main'; self._hide_subscreens()
        self.menu_title.text='ASHFALL'; self.menu_subtitle.text='THE LAST CHAMBER'
        self.menu_active=True; self.settings_open=False; self.game.paused=True
        for w in self.menu_buttons:w.opacity=1; w.disabled=False
        self.menu_title.opacity=1; self.menu_subtitle.opacity=1; self.menu_shade.opacity=1
        self.settings_label.opacity=0; self.settings_brightness_title.opacity=0; self.settings_brightness.opacity=0; self.settings_brightness_value.opacity=0
        self.settings_back.opacity=0; self.settings_back.disabled=True
        for gear in self.gears:gear.opacity=1
        self.left.opacity=0; self.aim.opacity=0
        for b in self.buttons:b.opacity=0; b.disabled=True
        self.swap_btn.opacity=0; self.swap_btn.disabled=True; self.pause_btn.opacity=0; self.pause_btn.disabled=True
        self.hud.opacity=0; self.scrap_hud.opacity=0; self.notice.opacity=0; self.objective.opacity=0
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
        self.menu_active=False; self.settings_open=False; self.game.paused=False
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
        self.settings_back.opacity=1; self.settings_back.disabled=False
        for gear in self.gears:gear.opacity=1
    def set_menu_brightness(self, _slider, value):
        # Higher value means a brighter menu (less dark overlay).
        shade_alpha = .72 - (float(value) / 100.0) * .52
        if hasattr(self, 'menu_shade_color'):
            self.menu_shade_color.a = shade_alpha
        if hasattr(self, 'settings_brightness_value'):
            self.settings_brightness_value.text = str(int(round(value))) + '%'

    def close_settings(self):
        self.settings_open=False; self.menu_title.text='ASHFALL'; self.menu_subtitle.opacity=1
        self.settings_label.opacity=0; self.settings_brightness_title.opacity=0; self.settings_brightness.opacity=0; self.settings_brightness_value.opacity=0
        self.settings_back.opacity=0; self.settings_back.disabled=True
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
            logging.info('SWAP_APPLY_END weapon=%s', self.game.weapon)
            for handler in logging.getLogger().handlers: handler.flush()
        except BaseException:
            logging.exception('SWAP_APPLY_EXCEPTION')
            for handler in logging.getLogger().handlers: handler.flush()
    def set_hit(self,v):self.game.hit_held=v
    def set_direction(self,direction,pressed):
        self.direction_buttons[direction]=pressed
        self.game.move[0]=float(self.direction_buttons[1])-float(self.direction_buttons[-1])
    def set_jump(self,pressed):
        self.game.move[1]=1.0 if pressed else 0.0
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
        # A single small button cycles sword <-> bow; kept beside the HUD.
        swap=btn*.62
        self.swap_btn.size=(swap,swap); self.swap_btn.pos=(w-btn*2.05,h*.245)
        self.objective.size=(w*.22,h*.17); self.objective.pos=(w*.75,h*.64)
        self.objective.font_size=max(10,unit*.018); self.objective.text_size=self.objective.size
        shop_w=min(w*.31,btn*2.35); shop_h=btn*.58
        tab_w=min(w*.19,btn*1.55); tab_h=btn*.55
        for i,b in enumerate(self.shop_category_buttons):
            b.size=(tab_w,tab_h); b.pos=(w*.5-tab_w*1.58+i*tab_w*1.08,h*.61)
        category_rows={'weapons':0,'abilities':0,'health':0}
        for b in self.shop_buttons:
            row=category_rows[b.shop_category]//2; col=category_rows[b.shop_category]%2
            category_rows[b.shop_category]+=1
            b.size=(shop_w,shop_h); b.pos=(w*.5-shop_w*1.04+col*shop_w*1.08,h*.43-row*shop_h*1.18)
        nav_w=min(w*.28,btn*2.05); nav_h=btn*.58
        for i,b in enumerate(self.shop_nav_buttons):
            b.size=(nav_w,nav_h); b.pos=(w*.5-nav_w*1.04+i*nav_w*1.08,h*.075)
        self.shop_title.size=(w*.62,h*.09); self.shop_title.pos=(w*.19,h*.76)
        self.shop_title.font_size=max(16,unit*.035); self.shop_title.text_size=self.shop_title.size
        self.hud.size=(w*.48,h*.06); self.hud.pos=(w*.36,h*.89); self.hud.font_size=max(10,unit*.018); self.hud.text_size=self.hud.size
        self.scrap_hud.size=(unit*.16,unit*.05); self.scrap_hud.pos=(unit*.39,h*.89); self.scrap_hud.font_size=max(10,unit*.018); self.scrap_hud.text_size=self.scrap_hud.size
        self.notice.size=(w*.5,h*.07); self.notice.pos=(w*.25,h*.79); self.notice.font_size=max(13,unit*.027); self.notice.text_size=self.notice.size
        self.restart.size=(btn*1.6,btn*.7); self.restart.pos=(w*.42,h*.43)
        self.pause_btn.size=(btn*.95,btn*.48); self.pause_btn.pos=(w-btn*1.10,h*.90)
        self.menu_title.size=(w*.48,h*.16); self.menu_title.pos=(w*.08,h*.70); self.menu_title.font_size=max(28,unit*.085)
        self.menu_subtitle.size=(w*.45,h*.07); self.menu_subtitle.pos=(w*.09,h*.65); self.menu_subtitle.font_size=max(12,unit*.027)
        self.gears[0].size=(unit*.34,unit*.34); self.gears[0].pos=(w*.12,h*.22)
        self.gears[1].size=(unit*.22,unit*.22); self.gears[1].pos=(w*.39,h*.18)
        menu_w=min(w*.27,unit*.40); menu_h=btn*.72
        for i,b in enumerate(self.menu_buttons):
            b.size=(menu_w,menu_h); b.pos=(w-menu_w-w*.07,h*.67-i*(menu_h*1.08))
        self.settings_label.size=(w*.43,h*.30); self.settings_label.pos=(w*.51,h*.43); self.settings_label.font_size=max(13,unit*.026); self.settings_label.text_size=self.settings_label.size
        self.settings_brightness_title.size=(w*.34,h*.055); self.settings_brightness_title.pos=(w*.55,h*.32); self.settings_brightness_title.font_size=max(12,unit*.023); self.settings_brightness_title.text_size=self.settings_brightness_title.size
        self.settings_brightness.size=(w*.30,h*.055); self.settings_brightness.pos=(w*.57,h*.25)
        self.settings_brightness_value.size=(w*.08,h*.055); self.settings_brightness_value.pos=(w*.86,h*.25); self.settings_brightness_value.font_size=max(11,unit*.022); self.settings_brightness_value.text_size=self.settings_brightness_value.size
        self.settings_back.size=(menu_w*.72,menu_h); self.settings_back.pos=(w-menu_w*.85-w*.07,h*.12)
        self.menu_shade.pos=self.pos; self.menu_shade.size=self.size
        self.slot_title.size=(w*.58,h*.20); self.slot_title.pos=(w*.18,h*.66); self.slot_title.font_size=max(14,unit*.032); self.slot_title.text_size=self.slot_title.size
        for i,b in enumerate(self.slot_buttons):
            b.size=(w*.42,menu_h*1.15); b.pos=(w*.29,h*.52-i*(menu_h*1.42))
        self.slot_back.size=(w*.22,menu_h); self.slot_back.pos=(w*.39,h*.10)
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
            self.net_title.pos=(w*.14,h*.79)
            self.net_back.pos=(w*.04,h*.88)
            self.ip_input.pos=((w-field_w)*.5,h*.65)
            self.join_ip_btn.pos=((w-field_w)*.5,h*.54)
            self.net_status.pos=(w*.09,h*.035)
            room_h=max(30,min(menu_h*.72,h*.075))
            room_gap=room_h*1.16
            for i,b in enumerate(self.room_buttons):
                b.size=(w*.76,room_h); b.pos=(w*.12,h*.44-i*room_gap)
        else:
            self.net_title.pos=(w*.14,h*.81)
            self.net_back.pos=(w*.04,h*.035)
            self.nick_input.pos=((w-field_w)*.5,h*.68)
            self.ip_input.pos=((w-field_w)*.5,h*.56)
            self.join_ip_btn.pos=((w-field_w)*.5,h*.44)
            # Four large actions in a 2x2 grid, with clear spacing.
            action_w=w*.39; action_h=max(32,min(menu_h*.82,h*.09))
            action_x=(w-action_w*2-w*.035)*.5
            for i,b in enumerate(self.net_buttons):
                col=i%2; row=i//2
                b.size=(action_w,action_h)
                b.pos=(action_x+col*(action_w+w*.035),h*.27-row*(action_h*1.22))
            self.net_status.pos=(w*.09,h*.035)
        sbw=w*.105; sbh=btn*.48
        for i,b in enumerate(self.sandbox_buttons):
            row=i//6; col=i%6
            b.size=(sbw,sbh); b.pos=(w*.015+col*(sbw*1.04),h*.91-row*(sbh*1.18))
    def sync(self,dt):
        g=self.game
        service=self.room_service
        if service.net_role=='client':
            service.send({'type':'input','seq':service.net_seq,'move':list(self.left.vector),'aim':list(self.aim.vector),'attack':bool(g.hit_held),'fire':bool(g.fire_held),'weapon':g.weapon})
            service.net_seq+=1
            state=service.latest_state
            if state and state.get('type')=='snapshot':
                self.remote_player=state.get('player')
                # Client receives the authoritative host world/player snapshot.
                host=state.get('host') or {}
                if host:
                    g.px=float(host.get('x',g.px)); g.py=float(host.get('y',g.py)); g.health=int(host.get('hp',g.health))
                    g.level=int(host.get('level',g.level)); g.camera=float(host.get('camera',g.camera))
        elif service.net_role=='host':
            inp=service.peer_input
            if inp:
                mv=inp.get('move',[0,0]); aim=inp.get('aim',[1,0])
                if isinstance(mv,list) and len(mv)==2: self.remote_player={'x':float(mv[0]),'y':float(mv[1]),'aim':aim,'weapon':inp.get('weapon','sword')}
            self._net_tick+=dt
            if self._net_tick>=.05:
                self._net_tick=0.0
                service.send({'type':'snapshot','seq':service.net_seq,'host':{'x':g.px,'y':g.py,'hp':g.health,'level':g.level,'camera':g.camera},'player':self.remote_player})
                service.net_seq+=1
        if g.in_shop and not self._was_in_shop:
            self.shop_category='weapons'
        self._was_in_shop=g.in_shop
        if self.menu_active:
            self._set_sandbox_controls(False)
            return
        self._set_sandbox_controls(bool(g.sandbox_mode))
        g.move[0]=self.left.vector[0]
        g.move[1]=max(g.move[1],0.0)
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
        self.hud.text=(f"[b]ASHFALL[/b]  {g.level:02d}/26  {g.stage_name()}   HP {g.health}/{g.max_health}   BANDAGES {g.medkits}   ARROWS {g.ammo}   {g.weapon.upper()}" + (f"   CO-OP: {self.local_nick} + {service.peer_nick}" if service.net_role in ('host','client') else ''))
        self.scrap_hud.text=f'[b]SCRAP {g.scrap}/300[/b]'
        mini=next((e for e in g.enemies if e['kind']=='mini_boss'),None)
        final=next((e for e in g.enemies if e['kind']=='boss'),None)
        if g.msg_t>0: self.notice.text=f"[b]{g.message}[/b]"
        elif final: self.notice.text=f"[b]FINAL BOSS: {final['hp']}/{final['max']} HP[/b]"
        elif mini: self.notice.text=f"[b]MINI-BOSS: {mini['hp']}/{mini['max']} HP[/b]"
        elif not g.enemies: self.notice.text="[b]EXIT OPEN — REACH THE BEACON[/b]"
        else: self.notice.text=f"DEFEAT ALL HOSTILES: {len(g.enemies)} LEFT"
        self.left.opacity=1; self.aim.opacity=0 if g.in_shop else 1
        # Re-enable gameplay controls after the main menu has disabled them.
        # Visibility alone is not enough: GameActionButton checks `disabled`.
        self.jump.opacity=1; self.jump.disabled=False
        self.dash.opacity=0 if g.in_shop else 1; self.dash.disabled=g.in_shop
        self.med.opacity=0 if g.in_shop else 1; self.med.disabled=g.in_shop
        self.fire.opacity=1 if g.weapon=='bow' and not g.in_shop else 0
        self.fire.disabled=(g.weapon!='bow' or g.in_shop)
        self.hit.opacity=1 if g.weapon=='sword' and not g.in_shop else 0
        self.hit.disabled=(g.weapon!='sword' or g.in_shop)
        self.swap_btn.opacity=0 if g.in_shop else 1; self.swap_btn.disabled=g.in_shop
        self.objective.opacity=0 if g.in_shop or g.won else 1
        self.objective.text=("[b]PASSAGE REQUIREMENTS[/b]\n" + ("[color=75d99b]✓[/color] Defeat all monsters\n" if not g.enemies else f"[color=d98b70]•[/color] Defeat {len(g.enemies)} monsters\n") + ("[color=75d99b]✓[/color] Reach the green exit" if not g.enemies else "[color=d98b70]•[/color] Exit locked"))
        self.shop_title.opacity=1 if g.in_shop else 0
        self.shop_title.text=(f"[b]SAFE ROOM — MERCHANT[/b]\nScrap: {g.scrap}  |  HP: {g.health}/{g.max_health}\nDash: {g.dash_damage}  |  Armor: {g.armor_level}/5  |  Bow supercharge: {'YES' if g.supercharge_unlocked else 'NO'}") if g.in_shop else ''
        for b in self.shop_category_buttons:
            b.opacity=1 if g.in_shop else 0; b.disabled=not g.in_shop
            b.fill=(.42,.34,.19,.99) if b.caption.lower()==self.shop_category else (.25,.29,.25,.98)
            b.draw()
        for b in self.shop_buttons:
            visible=g.in_shop and b.shop_category==self.shop_category
            b.opacity=1 if visible else 0; b.disabled=not visible
            if b.caption.startswith('SUPER CHARGE') and g.supercharge_unlocked:
                b.caption='SUPER CHARGE — OWNED'
                b.lbl.text=b.caption
                b.disabled=True
        for b in self.shop_nav_buttons:
            b.opacity=1 if g.in_shop else 0; b.disabled=not g.in_shop
        self.swap_btn.opacity=0 if g.in_shop else 1; self.swap_btn.disabled=g.in_shop
        self.hud.opacity=0 if g.in_shop else 1; self.scrap_hud.opacity=0 if g.in_shop else 1; self.notice.opacity=0 if g.in_shop else 1
        self.restart.opacity=1 if g.dead or g.won else 0;self.restart.disabled=not (g.dead or g.won)
        self.pause_btn.opacity=0 if g.in_shop or g.dead or g.won else 1; self.pause_btn.disabled=self.pause_btn.opacity==0
        if g.won:self.restart.lbl.text='PLAY AGAIN'


class AshfallApp(App):
    def build(self):
        Window.clearcolor=(.01,.015,.02,1)
        save_path=os.path.join(self.user_data_dir,'ashfall_progress.json')
        return AshfallRoot(save_path=save_path)

if __name__=='__main__': AshfallApp().run()
