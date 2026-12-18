"""Ocean Apex — original endless fish survival game, using supplied artwork."""
import argparse
import json
import math
import os
import random
from functools import lru_cache
from pathlib import Path
import pygame

ROOT = Path(__file__).resolve().parent
W, H = 1100, 700
V = pygame.Vector2
BASE = 42.0
RATIO = 1.13
BIOMES = [
    ("Sunlit Lagoon", "lagoon", (105, 235, 220)),
    ("Coral Gardens", "reef", (100, 240, 205)),
    ("Bluewater", "open", (112, 207, 255)),
    ("Twilight Sea", "deep", (185, 181, 255)),
]
RANKS = ["Hatchling", "Reef Runner", "Hunter", "Reef Champion", "Ocean Hunter",
         "Deepwater Giant", "Leviathan", "Ocean Apex"]
DIFFICULTIES = ["Relaxed", "Normal", "Hard"]
EVENTS = ["Feeding frenzy", "Ocean current", "Predator migration", "Pearl shoal"]
WHITE = (232, 248, 255)
MUTED = (157, 204, 222)
GREEN = (117, 255, 177)
RED = (255, 124, 119)
GOLD = (255, 221, 116)

def limit(v, n):
    return v.normalize() * n if v.length_squared() > n*n else v

def direction(v):
    return v.normalize() if v.length_squared() > 1e-8 else V()

def random_dir():
    return V(1, 0).rotate(random.uniform(0, 360))

def can_eat(a, b):
    return a.size >= b.size * RATIO

def touching(a, b):
    delta = a.pos - b.pos
    return delta.x**2 + (1.45*delta.y)**2 < (0.32*(a.size+b.size))**2

def level_target(level):
    return BASE * 1.48 ** level

def save_path():
    if os.name == "nt":
        folder = Path(os.environ.get("APPDATA", str(Path.home()))) / "OceanApex"
    else:
        folder = Path(os.environ.get("XDG_DATA_HOME", str(Path.home()/".local/share"))) / "ocean-apex"
    return folder / "records.json"

def load_record():
    try:
        data = json.loads(save_path().read_text())
        return {k: max(0, int(data.get(k,0))) for k in ("score","level","size")}
    except (OSError, ValueError, TypeError, AttributeError):
        return {"score":0,"level":0,"size":0}

class Art:
    def __init__(self):
        sheet = pygame.image.load(str(ROOT/"assets/fish.png")).convert_alpha()
        self.frames = {}
        for skin in range(12):
            group, col = divmod(skin, 4)
            for frame in range(4):
                # Ordinary swimming row, plus attack row (open mouth).
                for attack in (False, True):
                    row = group*8 + (6 if attack else 1)
                    cell = sheet.subsurface((64*(col*4+frame),64*row,64,64))
                    self.frames[skin,frame,attack] = cell.copy()
        self.ocean = {name:pygame.transform.smoothscale(
            pygame.image.load(str(ROOT/"assets"/(name+".jpg"))).convert(),(512,512))
            for _,name,_ in BIOMES}

    @lru_cache(maxsize=384)
    def fish(self, skin, frame, size, right, attack):
        # Keep a consistent origin across the animation frames.
        img = self.frames[skin,frame,attack]
        img = pygame.transform.scale(img,(size,size))
        return pygame.transform.flip(img,True,False) if right else img

class Fish:
    def __init__(self, pos, size, skin, boss=False):
        self.pos = V(pos)
        self.vel = random_dir()*30
        self.size = float(size)
        self.skin = skin
        self.boss = boss
        self.right = self.vel.x>0
        self.phase = random.random()*5
        self.think = 0
        self.heading = random_dir()
        self.target = None
        self.flee = False
        self.attack = 0
        self.alive = True
        self.eaten = 0
    def grow(self, prey, factor):
        self.size = math.sqrt(self.size**2 + factor*prey.size**2)
        self.eaten += 1
        self.attack = .32

class Game:
    def __init__(self, art, skin=0, difficulty=1):
        self.art = art
        self.difficulty = difficulty
        self.player = Fish((0,0), BASE, skin)
        self.fish = []
        self.pickups = []
        self.jellies = []
        self.particles = []
        self.cam = V()
        self.zoom = 1.35
        self.level = 1
        self.health = 4 if difficulty==0 else 3
        self.max_health = self.health
        self.stamina = 100.
        self.invuln = 2.5
        self.score = 0
        self.combo = 0
        self.combo_time = 0
        self.elapsed = 0
        self.spawn_timer = 0
        self.item_timer = 3
        self.hazard_timer = 7
        self.event = None
        self.event_left = 0
        self.next_event = 24
        self.boss_due = False
        self.bosses = 0
        self.npc_meals = 0
        self.toast = "Eat the smaller fish. Avoid the larger ones!"
        self.toast_time = 5
        self.dead = False
        self.apex = False
        self.best = load_record()
        self.saved = False
        for _ in range(35):
            self.spawn(initial=True)

    @property
    def unit(self):
        return 1/self.zoom

    @property
    def biome(self):
        return BIOMES[min(3,(self.level-1)//2)]

    def notify(self, msg, seconds=3.5):
        self.toast, self.toast_time = msg, seconds

    def spawn(self, initial=False, kind=None):
        p = self.player
        u = self.unit
        if initial:
            angle = random.uniform(0,360)
            offset = V(random.uniform(160, W*.53),0).rotate(angle)*u
        else:
            if random.random()<.5:
                offset = V(random.choice((-1,1))*(W/2+random.uniform(35,160)),
                           random.uniform(-H/2-100,H/2+100))*u
            else:
                offset = V(random.uniform(-W/2-100,W/2+100),
                           random.choice((-1,1))*(H/2+random.uniform(35,130)))*u
        if kind=="boss":
            relative = 1.65
        elif kind=="prey" or (initial and random.random()<.8):
            relative = random.uniform(.26,.81)
        elif kind=="predator":
            relative = random.uniform(1.24,1.9)
        else:
            roll = random.random()
            predator_chance = min(.42,.16+.023*self.level + (self.difficulty-1)*.07)
            if roll < predator_chance:
                relative = random.uniform(1.16,1.95)
            elif roll < predator_chance+.12:
                relative = random.uniform(.91,1.10)
            else:
                relative = random.uniform(.27,.84)
        f = Fish(self.cam+offset,p.size*relative,random.randrange(12),kind=="boss")
        if f.boss:
            f.skin=11
        self.fish.append(f)
        return f

    def item(self, kind=None):
        kind = kind or random.choices(["pearl","heart","boost"],[6,2,3])[0]
        pos = self.player.pos + random_dir()*random.uniform(110,440)*self.unit
        self.pickups.append([pos,kind,25.])

    def burst(self, pos, color, n=8):
        for _ in range(n):
            self.particles.append([V(pos),random_dir()*random.uniform(18,95)*self.unit,
                                   random.uniform(.25,.75),color])
        if len(self.particles)>230:
            self.particles=self.particles[-230:]

    def hurt(self, source, msg):
        if self.invuln > 0:
            return
        self.health -= 1
        self.invuln = 2.3
        self.combo = 0
        push = direction(self.player.pos-source)
        if not push.length_squared():
            push = random_dir()
        self.player.pos += push * (35*self.unit)
        self.player.vel = push*220*self.unit
        self.burst(self.player.pos, RED, 16)
        self.notify(msg)
        if self.health<=0:
            self.dead = True
            self.record()

    def record(self):
        if self.saved:
            return
        self.best = {k:max(self.best[k],v) for k,v in
                     {"score":self.score,"level":self.level,"size":int(self.player.size)}.items()}
        try:
            path=save_path()
            path.parent.mkdir(parents=True,exist_ok=True)
            temp=path.with_suffix(".tmp")
            temp.write_text(json.dumps(self.best,indent=2))
            temp.replace(path)
        except OSError:
            pass
        self.saved=True

    def choose_ai(self, f, all_fish):
        # An animal targets the closest threat first, otherwise a nearby meal.
        # Search limited to visible-world distances to keep the ecosystem light.
        u=self.unit
        threat=None
        prey=None
        threat_d=(185*u+f.size*.6)**2
        prey_d=(240*u+f.size*.5)**2
        for other in all_fish:
            if other is f or not other.alive:
                continue
            d=(f.pos-other.pos).length_squared()
            if can_eat(other,f) and d<threat_d:
                threat,threat_d=other,d
            if can_eat(f,other) and d<prey_d:
                prey,prey_d=other,d
        f.target = threat or prey
        f.flee = threat is not None
        if f.target is None:
            f.heading = direction(f.heading + random_dir()*.48)
        f.think=random.uniform(.17,.31)

    def advance_level(self):
        while self.player.size>=level_target(self.level):
            self.level+=1
            self.health=min(self.max_health,self.health+1)
            self.stamina=100
            self.invuln=max(2.0,self.invuln)
            self.score+=100*self.level
            if self.level % 3 == 0:
                self.boss_due=True
            if self.level==8:
                self.apex=True
                self.notify("OCEAN APEX! You reached the final rank — keep growing!",7)
            else:
                self.notify("Level %d  |  %s  •  +1 health (up to max)" %
                            (self.level,RANKS[min(7,self.level-1)]),5)

    def update(self, dt, move=V(), dash=False):
        if self.dead:
            return
        p=self.player
        self.elapsed += dt
        self.invuln=max(0,self.invuln-dt)
        self.toast_time=max(0,self.toast_time-dt)
        self.combo_time=max(0,self.combo_time-dt)
        if self.combo_time==0: self.combo=0
        # Camera gradually zooms out so even a giant remains manageable.
        self.zoom += (max(1e-100, (65+min(63,9*(self.level-1)))/p.size)-self.zoom)*min(1,dt*2)
        u=self.unit
        self.next_event-=dt
        if self.event_left>0:
            self.event_left-=dt
            if self.event_left<=0:
                self.event=None
                self.next_event=24
        elif self.next_event<=0:
            self.event=random.choice(EVENTS if self.level>=2 else EVENTS[:2])
            self.event_left=18
            self.notify(self.event+"!",4)
            if self.event=="Feeding frenzy":
                for _ in range(12): self.spawn(kind="prey")
            elif self.event=="Predator migration":
                for _ in range(6): self.spawn(kind="predator")
            elif self.event=="Pearl shoal":
                for _ in range(7): self.item("pearl")
        self.current=(V(1,.25)*55*u if self.event=="Ocean current" else V())
        moving=move.length_squared()>.001
        boosted=dash and moving and self.stamina>1
        if boosted: self.stamina=max(0,self.stamina-35*dt)
        else: self.stamina=min(100,self.stamina+19*dt)
        speed=390 if boosted else 235
        desired=limit(move,1)*speed*u + self.current
        p.vel += (desired-p.vel)*min(1,dt*8)
        p.pos += p.vel*dt
        if abs(p.vel.x)>5*u: p.right=p.vel.x>0
        self.cam += (p.pos-self.cam)*min(1,dt*5.5)
        all_fish=self.fish+[p]
        for f in self.fish:
            f.think-=dt
            f.attack=max(0,f.attack-dt)
            if f.think<=0:
                self.choose_ai(f,all_fish)
            aim=f.heading
            if f.target is not None and f.target.alive:
                aim=direction(f.target.pos-f.pos)*(-1 if f.flee else 1)
            elif (f.pos-p.pos).length()>W*.7*u:
                aim=direction(p.pos-f.pos)
            rel=f.size/p.size
            fspeed=max(65,min(166,145/(rel**.18)))
            if f.flee: fspeed*=1.10
            if f.boss: fspeed*=.85
            if f.target is p and not f.flee: fspeed*= [0.72,0.90,1.15][self.difficulty]
            f.vel+=(aim*fspeed*u+self.current*.75-f.vel)*min(1,dt*3.8)
            f.pos+=f.vel*dt
            if abs(f.vel.x)>3*u: f.right=f.vel.x>0
        # Fish-to-fish predation. Dead animals are skipped immediately.
        for a in sorted(self.fish,key=lambda x:x.size,reverse=True):
            if not a.alive: continue
            for b in self.fish:
                if b is not a and b.alive and can_eat(a,b) and touching(a,b):
                    b.alive=False
                    a.grow(b,.48)
                    self.npc_meals+=1
                    if (a.pos-p.pos).length_squared()<(W*u)**2:
                        self.burst(b.pos,(178,226,239),4)
        # Player has hearts and a grace period, unlike ordinary fish.
        p.attack=max(0,p.attack-dt)
        for f in self.fish:
            if not f.alive or not touching(p,f): continue
            if can_eat(p,f):
                f.alive=False
                p.grow(f,.55)
                self.combo=min(8,self.combo+1)
                self.combo_time=4
                self.score+=int((16+35*f.size/p.size)*self.combo)
                self.stamina=min(100,self.stamina+5)
                self.burst(f.pos,GREEN,9)
                if f.boss:
                    self.bosses+=1
                    self.score+=1000
                    self.notify("Leviathan defeated! +1000 points",5)
            elif can_eat(f,p):
                self.hurt(f.pos,"Predator bite! Swim away or use boost.")
        if self.dead: return
        self.advance_level()
        maxdist=W*1.30*self.unit
        self.fish=[f for f in self.fish if f.alive and (f.pos-p.pos).length_squared()<maxdist**2]
        self.spawn_timer-=dt
        target=min(72,38+self.level*3 +(10 if self.event=="Feeding frenzy" else 0))
        if self.spawn_timer<=0:
            self.spawn_timer=.15
            if len(self.fish)<target:
                for _ in range(min(3,target-len(self.fish))):
                    self.spawn()
        if self.boss_due and not any(f.boss for f in self.fish):
            self.spawn(kind="boss")
            self.boss_due=False
            self.notify("Leviathan sighted! Grow larger before hunting it.",5)
        self.item_timer-=dt
        if self.item_timer<=0:
            self.item_timer=random.uniform(4,8)
            if len(self.pickups)<12: self.item()
        pickups=[]
        for pos,kind,life in self.pickups:
            if (pos-p.pos).length() < p.size*.37+12*u:
                if kind=="heart":
                    self.health=min(self.max_health,self.health+1)
                    self.score+=30
                elif kind=="boost":
                    self.stamina=100
                    self.score+=30
                else:
                    self.score+=150
                self.burst(pos,GOLD)
                continue
            if life>dt and (pos-p.pos).length()<maxdist:
                pickups.append([pos,kind,life-dt])
        self.pickups=pickups
        self.hazard_timer-=dt
        if self.level>=2 and self.hazard_timer<=0:
            self.hazard_timer=random.uniform(4,8)
            if len(self.jellies)<min(10,self.level+1):
                self.jellies.append([p.pos+random_dir()*random.uniform(270,490)*u,random.random()*6,30])
        hazards=[]
        for pos,phase,life in self.jellies:
            pos+=V(math.sin(self.elapsed+phase)*14,-9)*u*dt
            if (pos-p.pos).length()<p.size*.30+13*u:
                self.hurt(pos,"Jellyfish sting! Keep clear of the tentacles.")
            if life>dt and (pos-p.pos).length()<maxdist: hazards.append([pos,phase,life-dt])
        self.jellies=hazards
        if self.dead: return
        for part in self.particles:
            part[0]+=part[1]*dt
            part[2]-=dt
        self.particles=[part for part in self.particles if part[2]>0]

    def screenpos(self,pos):
        return (pos-self.cam)*self.zoom+V(W/2,H/2)

class UI:
    def __init__(self, canvas):
        self.s=canvas
        self.fonts={n:pygame.font.SysFont("dejavusans",n,bold=n>=24) for n in [13,15,18,20,24,30,42,60]}
    def text(self, text, xy, size=18, color=WHITE, align="left"):
        surf=self.fonts[size].render(str(text),True,color)
        rect=surf.get_rect()
        if align=="right": rect.topright=xy
        elif align=="center": rect.midtop=xy
        else: rect.topleft=xy
        self.s.blit(surf,rect)
    def panel(self,rect,alpha=205):
        r=pygame.Rect(rect)
        surface=pygame.Surface(r.size,pygame.SRCALPHA)
        pygame.draw.rect(surface,(8,29,49,alpha),surface.get_rect(),border_radius=13)
        pygame.draw.rect(surface,(100,184,205,100),surface.get_rect(),1,border_radius=13)
        self.s.blit(surface,r)
    def bar(self, rect, value, color):
        r=pygame.Rect(rect)
        pygame.draw.rect(self.s,(27,65,82),r,border_radius=5)
        n=int(r.w*max(0,min(1,value)))
        if n: pygame.draw.rect(self.s,color,(r.x,r.y,n,r.h),border_radius=5)
    def button(self, rect, label, primary=False):
        r=pygame.Rect(rect)
        pygame.draw.rect(self.s,(21,125,130) if primary else (23,63,86),r,border_radius=9)
        pygame.draw.rect(self.s,(101,217,218) if primary else (75,126,145),r,1,border_radius=9)
        self.text(label,(r.centerx,r.y+10),20,WHITE,"center")
    def background(self, game):
        _,name,_=game.biome
        tile=game.art.ocean[name]
        ox=int(-game.cam.x*game.zoom*.28)%512
        oy=int(-game.cam.y*game.zoom*.28)%512
        for y in range(oy-512,H,512):
            for x in range(ox-512,W,512):
                self.s.blit(tile,(x,y))
        shade=pygame.Surface((W,H),pygame.SRCALPHA)
        shade.fill((5,34,60,85 if name!="deep" else 110))
        self.s.blit(shade,(0,0))
        # Repeating ambient bubbles and drifting highlights, world anchored.
        t=game.elapsed
        for i in range(42):
            x=int((i*139.37-game.cam.x*game.zoom*.15)%W)
            y=int((i*113.71-game.cam.y*game.zoom*.15-t*(8+i%7))%H)
            pygame.draw.circle(self.s,(107,179,200),(x,y),2+i%4,1)
        # Sparse seabed-like coral silhouettes across a deterministic infinite grid.
        u=game.unit
        world_cell=340*u
        left=int(math.floor((game.cam.x-W*u/2)/world_cell))-1
        top=int(math.floor((game.cam.y-H*u/2)/world_cell))-1
        for ix in range(left,left+6):
            for iy in range(top,top+5):
                rng=random.Random(ix*92357^iy*72931)
                pos=game.screenpos(V((ix+rng.random())*world_cell,(iy+rng.random())*world_cell))
                x,y=map(int,pos)
                if rng.random()<.47:
                    color=(35,100,112) if name!="deep" else (53,70,105)
                    size=rng.randint(18,40)
                    for j in range(5):
                        ex=x+(j-2)*size//3
                        ey=y-rng.randint(size//2,size)
                        pygame.draw.line(self.s,color,(x,y),(ex,ey),3)
                        pygame.draw.circle(self.s,color,(ex,ey),3)
                else:
                    pygame.draw.ellipse(self.s,(32,90,110),(x,y,40,13))
    def draw_fish(self, game, f, player=False):
        pos=game.screenpos(f.pos)
        size=max(10,min(900,round(f.size*game.zoom/0.81)))
        if not (-size<pos.x<W+size and -size<pos.y<H+size): return
        if player:
            pygame.draw.ellipse(self.s,(139,248,255),
                (int(pos.x-size*.43),int(pos.y-size*.29),int(size*.86),int(size*.58)),2)
        elif f.boss:
            pygame.draw.ellipse(self.s,GOLD,
                (int(pos.x-size*.46),int(pos.y-size*.33),int(size*.92),int(size*.66)),3)
        frame=int(game.elapsed*8+f.phase)%4
        art=game.art.fish(f.skin,frame,size,f.right,f.attack>0)
        # The actual body center is below the 64x64 cell midpoint.
        self.s.blit(art,(int(pos.x-size*.47),int(pos.y-size*.53)))
        if not player:
            status=GREEN if can_eat(game.player,f) else RED if can_eat(f,game.player) else GOLD
            y=int(pos.y-size*.32)-5
            pygame.draw.circle(self.s,status,(int(pos.x),y),4 if f.boss else 3)
            if f.boss:
                self.text("LEVIATHAN",(int(pos.x),y-22),13,GOLD,"center")
    def draw(self,g):
        self.background(g)
        for pos,kind,life in g.pickups:
            x,y=map(int,g.screenpos(pos))
            color=GOLD if kind=="pearl" else GREEN if kind=="heart" else (114,227,255)
            pygame.draw.circle(self.s,(11,57,76),(x,y),13)
            pygame.draw.circle(self.s,color,(x,y),12,2)
            if kind=="heart":
                pygame.draw.line(self.s,color,(x-5,y),(x+5,y),3)
                pygame.draw.line(self.s,color,(x,y-5),(x,y+5),3)
            elif kind=="boost":
                pygame.draw.polygon(self.s,color,[(x+2,y-8),(x-5,y+1),(x,y+1),(x-2,y+8),(x+6,y-2),(x+1,y-2)])
            else:
                pygame.draw.circle(self.s,color,(x,y),6)
                pygame.draw.circle(self.s,WHITE,(x-2,y-2),2)
        for pos,phase,life in g.jellies:
            x,y=map(int,g.screenpos(pos))
            pygame.draw.ellipse(self.s,(218,136,237),(x-15,y-12,30,20))
            pygame.draw.arc(self.s,(255,207,247),(x-15,y-12,30,20),0,math.pi,2)
            for j in range(5):
                points=[(x-11+j*5+int(3*math.sin(k*.8+g.elapsed*4+phase+j)),y+3+k*3) for k in range(7)]
                pygame.draw.lines(self.s,(242,172,238),False,points,2)
        for f in sorted(g.fish,key=lambda x:x.size,reverse=True):
            self.draw_fish(g,f)
        if not g.dead and (g.invuln<=0 or int(g.invuln*9)%2==0):
            self.draw_fish(g,g.player,True)
        for pos,vel,life,color in g.particles:
            pygame.draw.circle(self.s,color,tuple(map(int,g.screenpos(pos))),max(1,int(life*5)))
        self.panel((14,14,375,130))
        self.text("LEVEL %d  /  %s"%(g.level,RANKS[min(7,g.level-1)]),(28,23),20)
        self.text(g.biome[0],(28,53),15,g.biome[2])
        progress=(g.player.size-level_target(g.level-1))/(level_target(g.level)-level_target(g.level-1))
        self.bar((28,78,345,10),progress,GREEN)
        self.text("Size %.0f  →  %.0f"%(g.player.size,level_target(g.level)),(28,94),15)
        self.text("Next rank",(373,94),15,MUTED,"right")
        self.text("Health",(28,118),13,MUTED)
        for i in range(g.max_health):
            pygame.draw.circle(self.s,RED if i<g.health else (54,76,95),(96+21*i,127),7)
        self.text("Boost",(200,118),13,MUTED)
        self.bar((245,122,128,9),g.stamina/100,(100,222,255))
        self.panel((W-253,14,239,153))
        self.text("SCORE",(W-239,23),13,MUTED)
        self.text(f"{g.score:,}",(W-239,40),30,GOLD)
        self.text(f"Eaten {g.player.eaten}    NPC meals {g.npc_meals}",(W-239,82),15)
        self.text(f"Bosses {g.bosses}    Best {max(g.score,g.best['score']):,}",(W-239,106),15,MUTED)
        largest=max([g.player.size]+[f.size for f in g.fish])
        self.text("Largest nearby: "+("YOU!" if largest==g.player.size else f"{largest:.0f}"),
                  (W-239,132),15,GREEN if largest==g.player.size else MUTED)
        if g.combo>1:
            self.text(f"{g.combo}× feeding combo",(W/2,20),24,GOLD,"center")
        if g.event:
            self.panel((W//2-150,57,300,38))
            self.text(f"{g.event}  •  {math.ceil(g.event_left)}s",(W//2,65),15,GOLD,"center")
        if g.toast_time>0:
            self.panel((W//2-345,H-114,690,42))
            self.text(g.toast,(W//2,H-103),15 if len(g.toast)>65 else 18,WHITE,"center")
        self.panel((14,H-55,640,41))
        self.text("WASD / arrows  •  Space / click: boost  •  M: mouse  •  P: pause",(25,H-44),15)
        # Local radar: not a global map, tracks only the active ecosystem.
        cx,cy=W-98,H-98
        pygame.draw.circle(self.s,(10,39,57),(cx,cy),78)
        pygame.draw.circle(self.s,(113,197,217),(cx,cy),78,1)
        pygame.draw.circle(self.s,(51,99,116),(cx,cy),39,1)
        for f in g.fish:
            d=(f.pos-g.player.pos)*g.zoom*.092
            if d.length()<74:
                c=GREEN if can_eat(g.player,f) else RED if can_eat(f,g.player) else GOLD
                pygame.draw.circle(self.s,c,(int(cx+d.x),int(cy+d.y)),4 if f.boss else 2)
        pygame.draw.circle(self.s,WHITE,(cx,cy),4)
        self.text("LOCAL RADAR",(cx,H-17),13,MUTED,"center")

    def overlay(self):
        shade=pygame.Surface((W,H),pygame.SRCALPHA)
        shade.fill((2,13,26,170))
        self.s.blit(shade,(0,0))

    def menu(self,g,skin,difficulty):
        self.background(g)
        for i,f in enumerate(g.fish[:22]):
            # Decorative preview using the actual fish artwork.
            f.pos=V(((i*137+g.elapsed*(22+i%5*5))%(W+180)-W/2-90)/g.zoom,
                    ((i*97)%H-H/2)/g.zoom)
            self.draw_fish(g,f)
        self.overlay()
        self.panel((W//2-300,45,600,610),240)
        self.text("OCEAN APEX",(W//2,72),60,WHITE,"center")
        self.text("Endless fish survival",(W//2,149),24,(125,226,233),"center")
        self.text("Hunt smaller fish. Grow. Rule the ocean.",(W//2,191),18,MUTED,"center")
        self.text("Choose your fish",(W//2,235),18,WHITE,"center")
        self.button((W//2-140,282,55,44),"‹")
        self.button((W//2+85,282,55,44),"›")
        sprite=g.art.fish(skin,int(g.elapsed*8)%4,100,True,False)
        self.s.blit(sprite,(W//2-50,250))
        self.text(f"{skin+1} / 12",(W//2,351),15,MUTED,"center")
        self.text("Difficulty",(W//2,388),18,WHITE,"center")
        for i,label in enumerate(DIFFICULTIES):
            self.button((W//2-222+i*151,420,143,44),label,i==difficulty)
        self.button((W//2-190,488,380,47),"Start swimming",True)
        self.text("Enter to start  •  F11 fullscreen",(W//2,548),15,MUTED,"center")
        self.text(f"Best score {g.best['score']:,}   |   Highest level {g.best['level']}",(W//2,583),18,GOLD,"center")
        self.text("Green: prey   •   Red: predators   •   Gold: similar size",(W//2,620),15,MUTED,"center")

    def pause(self,g,mouse):
        self.overlay()
        self.panel((W//2-245,174,490,355),240)
        self.text("PAUSED",(W//2,200),42,WHITE,"center")
        self.text("Control: "+("mouse" if mouse else "keyboard"),(W//2,265),18,MUTED,"center")
        self.button((W//2-170,310,340,44),"Resume  [P]",True)
        self.button((W//2-170,366,340,44),"Return to menu  [R]")
        self.text("M: switch control  •  F11: fullscreen",(W//2,435),15,MUTED,"center")
        self.text("Esc: pause / resume",(W//2,468),15,MUTED,"center")

    def gameover(self,g):
        self.overlay()
        self.panel((W//2-260,132,520,438),240)
        self.text("GAME OVER",(W//2,160),42,WHITE,"center")
        self.text("You reached level %d"%g.level,(W//2,223),24,GOLD,"center")
        self.text(f"Score {g.score:,}  •  Best {g.best['score']:,}",(W//2,268),20,WHITE,"center")
        self.text(f"Final size {g.player.size:.0f}  •  Fish eaten {g.player.eaten}",(W//2,306),18,MUTED,"center")
        self.text(f"Leviathans defeated: {g.bosses}",(W//2,336),18,MUTED,"center")
        self.button((W//2-180,390,360,45),"Swim again  [Enter]",True)
        self.button((W//2-180,452,360,45),"Main menu  [R]")
        self.text("The ocean has no end.",(W//2,520),15,MUTED,"center")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test",action="store_true",help="Run a headless mechanics/rendering test")
    args=parser.parse_args()
    if args.self_test:
        os.environ.setdefault("SDL_VIDEODRIVER","dummy")
        os.environ.setdefault("SDL_AUDIODRIVER","dummy")
    pygame.init()
    screen=pygame.display.set_mode((W,H),pygame.RESIZABLE)
    pygame.display.set_caption("Ocean Apex — endless fish survival")
    canvas=pygame.Surface((W,H)).convert()
    art=Art()
    ui=UI(canvas)
    if args.self_test:
        test(art,ui)
        pygame.quit()
        return
    clock=pygame.time.Clock()
    skin,difficulty=0,1
    game=Game(art,skin,difficulty)
    state="menu"
    mouse=False
    fullscreen=False
    running=True
    def layout():
        sw,sh=screen.get_size()
        scale=min(sw/W,sh/H)
        dw,dh=max(1,int(W*scale)),max(1,int(H*scale))
        return scale,(sw-dw)//2,(sh-dh)//2,dw,dh
    while running:
        dt=min(clock.tick(60)/1000,.05)
        scale,ox,oy,dw,dh=layout()
        def logical(pos):
            return V((pos[0]-ox)/scale,(pos[1]-oy)/scale)
        for e in pygame.event.get():
            if e.type==pygame.QUIT:
                running=False
            elif e.type==pygame.KEYDOWN:
                if e.key==pygame.K_F11:
                    fullscreen=not fullscreen
                    screen=pygame.display.set_mode((0,0),pygame.FULLSCREEN) if fullscreen else pygame.display.set_mode((W,H),pygame.RESIZABLE)
                elif e.key==pygame.K_m and state in ("play","pause"):
                    mouse=not mouse
                    game.notify("Mouse control" if mouse else "Keyboard control")
                elif state=="menu":
                    if e.key==pygame.K_ESCAPE: running=False
                    elif e.key==pygame.K_RETURN:
                        game=Game(art,skin,difficulty); state="play"
                    elif e.key in (pygame.K_LEFT,pygame.K_RIGHT):
                        skin=(skin+(-1 if e.key==pygame.K_LEFT else 1))%12
                    elif e.key in (pygame.K_UP,pygame.K_DOWN):
                        difficulty=(difficulty+(-1 if e.key==pygame.K_UP else 1))%3
                elif state=="play" and e.key in (pygame.K_p,pygame.K_ESCAPE):
                    state="pause"
                elif state=="pause":
                    if e.key in (pygame.K_p,pygame.K_ESCAPE): state="play"
                    elif e.key==pygame.K_r:
                        game.record(); game=Game(art,skin,difficulty); state="menu"
                elif state=="over":
                    if e.key==pygame.K_RETURN: game=Game(art,skin,difficulty); state="play"
                    elif e.key in (pygame.K_r,pygame.K_ESCAPE): game=Game(art,skin,difficulty); state="menu"
            elif e.type==pygame.MOUSEBUTTONDOWN and e.button==1:
                x,y=logical(e.pos)
                if state=="menu":
                    if pygame.Rect(W//2-140,282,55,44).collidepoint(x,y): skin=(skin-1)%12
                    if pygame.Rect(W//2+85,282,55,44).collidepoint(x,y): skin=(skin+1)%12
                    for i in range(3):
                        if pygame.Rect(W//2-222+i*151,420,143,44).collidepoint(x,y): difficulty=i
                    if pygame.Rect(W//2-190,488,380,47).collidepoint(x,y): game=Game(art,skin,difficulty); state="play"
                elif state=="pause":
                    if pygame.Rect(W//2-170,310,340,44).collidepoint(x,y): state="play"
                    elif pygame.Rect(W//2-170,366,340,44).collidepoint(x,y):
                        game.record(); game=Game(art,skin,difficulty); state="menu"
                elif state=="over":
                    if pygame.Rect(W//2-180,390,360,45).collidepoint(x,y): game=Game(art,skin,difficulty); state="play"
                    elif pygame.Rect(W//2-180,452,360,45).collidepoint(x,y): game=Game(art,skin,difficulty); state="menu"
        if state=="play":
            keys=pygame.key.get_pressed()
            if mouse:
                delta=logical(pygame.mouse.get_pos())-game.screenpos(game.player.pos)
                move=limit(delta/70,1)
            else:
                move=V(int(keys[pygame.K_RIGHT] or keys[pygame.K_d])-int(keys[pygame.K_LEFT] or keys[pygame.K_a]),
                       int(keys[pygame.K_DOWN] or keys[pygame.K_s])-int(keys[pygame.K_UP] or keys[pygame.K_w]))
            game.update(dt,move,keys[pygame.K_SPACE] or pygame.mouse.get_pressed()[0])
            if game.dead: state="over"
        elif state=="menu":
            game.elapsed+=dt
        if state=="menu": ui.menu(game,skin,difficulty)
        else:
            ui.draw(game)
            if state=="pause": ui.pause(game,mouse)
            elif state=="over": ui.gameover(game)
        scale,ox,oy,dw,dh=layout()
        screen.fill((0,0,0))
        screen.blit(pygame.transform.smoothscale(canvas,(dw,dh)) if (dw,dh)!=(W,H) else canvas,(ox,oy))
        pygame.display.flip()
    if state in ("play","pause","over"): game.record()
    pygame.quit()

def test(art,ui):
    import tempfile
    random.seed(5)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["XDG_DATA_HOME"]=tmp
        os.environ["APPDATA"]=tmp
        game=Game(art)
        game.fish=[]
        p=game.player
        a,b=Fish((300,0),40,1),Fish((300,0),18,2)
        game.fish=[a,b,Fish(p.pos,25,3)]
        game.update(.01)
        assert game.npc_meals==1 and a.size>40
        assert p.eaten==1 and p.size>BASE
        p.size=level_target(2)+1
        game.advance_level()
        assert game.level==3 and game.boss_due
        game.update(.01)
        assert any(f.boss for f in game.fish)
        boss=next(f for f in game.fish if f.boss)
        boss.size=p.size*.7
        boss.pos=V(p.pos)
        game.update(.01)
        assert game.bosses==1
        game.invuln=0
        game.fish=[Fish(p.pos,p.size*2,4)]
        before=game.health
        game.update(.01)
        assert game.health==before-1
        game.update(.01)
        assert game.health==before-1
        game.item("pearl")
        game.pickups[0][0]=V(p.pos)
        score=game.score
        game.update(.01)
        assert game.score>=score+150
        game.invuln=1000
        for i in range(2300):
            game.update(1/60,V(1,.15),i%180<40)
            if i%200==0: ui.draw(game)
        assert p.pos.x>1000 and game.npc_meals>1
        assert len(game.fish)<110
        ui.draw(game)
        ui.menu(Game(art),3,1)
        ui.draw(game); ui.pause(game,False)
        ui.draw(game); ui.gameover(game)
        game.record()
        assert load_record()["score"]==game.score
        print("PASS: sprite loading, NPC predation/growth, player growth, levels, boss, damage, grace period, pickups, scrolling, population cap, menus and record.")

if __name__=="__main__":
    main()
