#!/usr/bin/env python3
import json, secrets, threading, itertools, collections, os, sys, time, hashlib, base64, re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
ROOT=Path(__file__).parent
ROOMS={}; LOCK=threading.RLock(); RANKS='23456789TJQKA'; SUITS='shdc'

# A fresh 52-card deck, shuffled by the operating system CSPRNG.
# Never seed from time, player IDs, or the game state.
def fresh_deck():
    deck=[r+s for r in RANKS for s in SUITS]
    secrets.SystemRandom().shuffle(deck)
    return deck

# Canonical hand ordering: category first, then all tie-break ranks.
NAMES=['Старшая карта','Пара','Две пары','Тройка','Стрит','Флеш','Фулл-хаус','Каре','Стрит-флеш']
def straight_high(values):
    unique=set(values)
    if 14 in unique:unique.add(1)
    return next((high for high in range(14,4,-1) if all(high-i in unique for i in range(5))),0)

def best(cards):
    # Direct evaluation of five to seven cards, including two possible trips
    # and three pairs. Every returned tuple has a canonical tie-break order.
    if not 5<=len(cards)<=7 or len(set(cards))!=len(cards):raise ValueError('Некорректный набор карт.')
    values=[RANKS.index(c[0])+2 for c in cards]
    counts=collections.Counter(values);ordered=sorted(counts,reverse=True)
    suited=collections.defaultdict(list)
    for c,v in zip(cards,values):suited[c[1]].append(v)
    flushes=[sorted(v,reverse=True) for v in suited.values() if len(v)>=5]
    sf=max((straight_high(v) for v in flushes),default=0)
    if sf:return (8,sf)
    quads=[v for v in ordered if counts[v]==4]
    if quads:return (7,quads[0],next(v for v in ordered if v!=quads[0]))
    trips=[v for v in ordered if counts[v]>=3]
    if trips:
        full=[v for v in ordered if v!=trips[0] and counts[v]>=2]
        if full:return (6,trips[0],full[0])
    if flushes:return (5,*max(v[:5] for v in flushes))
    straight=straight_high(ordered)
    if straight:return (4,straight)
    if trips:return (3,trips[0],*[v for v in ordered if v!=trips[0]][:2])
    pairs=[v for v in ordered if counts[v]>=2]
    if len(pairs)>=2:return (2,pairs[0],pairs[1],next(v for v in ordered if v not in pairs[:2]))
    if pairs:return (1,pairs[0],*[v for v in ordered if v!=pairs[0]][:3])
    return (0,*ordered[:5])

def rank5(cards):return best(cards)
def winning_five(board, hole):
    # Prefer the board in equivalent five-card hands. All five cards must
    # have exactly the score used for the award, including kickers.
    candidates=itertools.combinations(board+hole,5)
    boardset=set(board)
    return list(max(candidates,key=lambda hand:(best(hand),sum(c in boardset for c in hand))))

def made_cards(five):
    score=best(five); category=score[0]
    if category in (0,4,5,6,8):return list(five)
    ranks=set(score[1:3] if category==2 else score[1:2])
    return [c for c in five if RANKS.index(c[0])+2 in ranks]

def combo_name(score):return 'Роял-флеш' if score==(8,14) else NAMES[score[0]]
def combo(cards):
    if len(cards)<2:return ''
    # Don't label ordinary unpaired hole cards as a made hand preflop.
    if len(cards)<5:return 'Пара' if cards[0][0]==cards[1][0] else ''
    return combo_name(best(cards))

REACTIONS=('😂','🔥','👏','😎','😱','😡','👍','🤝','💀','❤️')
def integer(value,lo,hi,default):
    return value if type(value) is int and lo<=value<=hi else default

def require(ok,msg):
    if not ok:raise ValueError(msg)
class Room:
    def __init__(self,code,name,settings=None):
        self.code=code;self.players=[];self.host=None;self.dealer=-1;self.hand=0;self.street='waiting';self.board=[];self.deck=[];self.turn=None;self.turn_serial=0;self.preactions={};self.pending=set();self.acted=set();self.target=0;self.minraise=20;self.logs=[];self.winners=[];self.result='';self.name=name;self.deadline=None;self.runout_at=None;self.password_hash=None;self.password_salt=secrets.token_hex(16)
        opts=settings if isinstance(settings,dict) else {}
        self.stack=integer(opts.get('stack'),200,100000,1000);self.bb=integer(opts.get('bb'),2,min(10000,self.stack//10),20);self.sb=max(1,self.bb//2)
        self.turn_time=integer(opts.get('turnTime'),15,90,35);self.rebuy_limit=integer(opts.get('rebuyLimit'),0,5,2);self.capacity=integer(opts.get('capacity'),2,9,9)
        self.blind_growth=integer(opts.get('blindGrowth'),0,100,50);self.blind_level=1;self.orbit_size=0;self.orbit_hands=0;self.table_photo=None;self.table_photo_version=0;self.returns=[];self.pots=[];self.showdown={};self.last_pot=0;self.auto_at=None;self.auto=True;self.started=False;self.chat=[];self.history=[];self.avatars={};self.last_seen=time.monotonic()
    def set_password(self,password):
        if password:self.password_hash=self.hash_password(password)
    def hash_password(self,password):
        return hashlib.pbkdf2_hmac('sha256',password.encode(),self.password_salt.encode(),100000)
    def check_password(self,password):
        require(not self.password_hash or secrets.compare_digest(self.password_hash,self.hash_password(password)), 'Неверный пароль комнаты.')
    def eligible(self):return [p for p in self.players if not p.get('left') and not p.get('away') and p['chips']>0]
    def schedule(self):
        if self.started and self.auto and self.street in ('waiting','done') and len(self.eligible())>=2:
            if self.auto_at is None:self.auto_at=time.monotonic()+12
        else:self.auto_at=None
    def expire(self):
        now=time.monotonic()
        for p in self.players:
            if not p.get('left') and now-p.get('seen',now)>100:p['away']=True
        if self.street in ('waiting','done'):
            self.schedule()
            if self.auto_at is not None and now>=self.auto_at:self.start(next(p for p in self.players if p['id']==self.host),automatic=True)
            return
        if self.runout_at is not None:
            if time.monotonic()>=self.runout_at:
                if self.street=='river':self.finish(True)
                else:
                    self.next_street()
                    self.runout_at=time.monotonic()+self.runout_delay()
            return
        if self.turn is not None and self.deadline is not None and time.monotonic()>=self.deadline:
            p=self.players[self.turn];self.log(p['name']+' — время вышло')
            self.act(p,'check' if p['bet']>=self.target else 'fold',0)
    def runout_delay(self):
        # Server-clock pacing; no extra board cards are sent before their street.
        return {'preflop':4,'flop':5,'turn':8,'river':4}[self.street]
    def update_blinds(self,active_count):
        # An orbit is the number of seats with chips when that orbit starts.
        # Freeze the length until its end, even if a player joins or busts.
        if self.orbit_size==0 or self.orbit_hands>=self.orbit_size:
            if self.orbit_size and self.blind_growth:
                self.blind_level+=1
                self.bb=min(1000000000,max(self.bb+1,(self.bb*(100+self.blind_growth)+99)//100))
                self.sb=max(1,self.bb//2)
                self.log(f'Новый круг #{self.blind_level} • блайнды {self.sb}/{self.bb}')
            self.orbit_size=active_count;self.orbit_hands=0
        self.orbit_hands+=1
    def set_table_photo(self,p,raw):
        require(p['id']==self.host,'Только хозяин комнаты может менять фото стола.')
        require(isinstance(raw,str),'Неверное фото.')
        if raw:
            try:data=base64.b64decode(raw,validate=True)
            except Exception:raise ValueError('Неверное фото.')
            require(4<len(data)<=500000 and data.startswith(b'\xff\xd8') and data.endswith(b'\xff\xd9'),'Допускается JPEG до 500 КБ.')
            self.table_photo=data;self.table_photo_version=secrets.randbelow(10**12)+1
            self.log('Хозяин изменил фото стола')
        else:
            self.table_photo=None;self.table_photo_version=0;self.log('Хозяин вернул стандартное сукно')
    def log(self,s):self.logs=(self.logs+[s])[-35:]
    def cleanup(self):
        if self.street not in ('waiting','done'):return
        olddealer=self.players[self.dealer]['id'] if self.dealer>=0 else None
        self.players=[p for p in self.players if not p.get('left')]
        self.dealer=next((i for i,p in enumerate(self.players) if p['id']==olddealer),-1)
    def join(self,name):
        self.cleanup()
        require(len(self.players)<self.capacity,'Стол заполнен.'); require(name.strip(),'Введите имя.')
        p=dict(id=secrets.token_hex(4),token=secrets.token_urlsafe(24),name=name.strip()[:20],chips=self.stack,rebuy=0,avatar=0,reaction=None,away=False,seen=time.monotonic(),timebank=30,cards=[],bet=0,total=0,fold=True,inhand=False,action='')
        self.players.append(p)
        if self.host is None:self.host=p['id']
        self.log(p['name']+' присоединился');self.schedule();return p
    def auth(self,t):
        p=next((p for p in self.players if not p.get('left') and secrets.compare_digest(p['token'],str(t))),None);require(p,'Сессия не найдена.');p['seen']=time.monotonic();p['away']=False;self.last_seen=p['seen'];return p
    def nextidx(self,i,eligible):
        for step in range(1,len(self.players)+1):
            j=(i+step)%len(self.players)
            if j in eligible:return j
        return None
    def live(self):return {i for i,p in enumerate(self.players) if p['inhand'] and not p['fold']}
    def able(self):return {i for i in self.live() if self.players[i]['chips']>0}
    def pay(self,i,n):
        p=self.players[i];n=min(n,p['chips']);p['chips']-=n;p['bet']+=n;p['total']+=n;return n
    def start(self,p,automatic=False):
        require(automatic or p['id']==self.host,'Только создатель комнаты может начать раздачу.');require(self.street in ('waiting','done'),'Раздача уже идёт.')
        self.cleanup()
        active={i for i,p in enumerate(self.players) if p in self.eligible()};require(len(active)>=2,'Нужно минимум два игрока с фишками.')
        self.preactions.clear();self.update_blinds(len(active));self.started=True;self.auto_at=None;self.last_pot=0;self.returns=[];self.pots=[];self.showdown={};self.hand+=1;self.runout_at=None;self.street='preflop';self.board=[];self.deck=fresh_deck();self.winners=[];self.result='';self.acted=set();self.minraise=self.bb
        self.dealer=self.nextidx(self.dealer,active)
        for i,p in enumerate(self.players):p.update(cards=[],bet=0,total=0,fold=i not in active,inhand=i in active,action='',timebank=30)
        order=[];j=self.dealer
        for _ in active:j=self.nextidx(j,active);order.append(j)
        for _ in range(2):
            for i in order:self.players[i]['cards'].append(self.deck.pop())
        sb=self.dealer if len(active)==2 else self.nextidx(self.dealer,active);bb=self.nextidx(sb,active)
        for i,n,label in [(sb,self.sb,'Малый блайнд'),(bb,self.bb,'Большой блайнд')]:self.players[i]['action']=f'{label} {self.pay(i,n)}'
        self.target=self.bb;self.pending=self.able();self.log(f'Раздача #{self.hand} • блайнды {self.sb}/{self.bb}');self.advance(bb)
    def advance(self,after):
        live=self.live();able=self.able()
        if len(live)==1:self.finish(False);return
        self.pending &= able
        if len(able)<=1:
            self.pending={i for i in able if self.players[i]['bet']<min(self.target,max((self.players[j]['bet'] for j in live if j!=i),default=0))}
        if self.pending:
            self.turn=self.nextidx(after,self.pending);self.turn_serial+=1;self.deadline=time.monotonic()+self.turn_time;self.execute_preaction();return
        if len(able)<=1:
            self.refund_uncalled()
            self.preactions.clear();self.turn=None;self.deadline=None;self.runout_at=time.monotonic()+self.runout_delay()
            self.log('Олл-ин • вскрытие карт');return
        if self.street=='river':self.finish(True);return
        self.next_street()
        self.pending=self.able();self.advance(self.dealer)
    def refund_uncalled(self):
        # Only the matched portion of a wager belongs in the pot.
        ranked=sorted(self.players,key=lambda p:p['bet'],reverse=True)
        if len(ranked)<2:return
        p=ranked[0];extra=p['bet']-ranked[1]['bet']
        if extra>0:
            p['bet']-=extra;p['total']-=extra;p['chips']+=extra
            self.returns.append(dict(id=p['id'],name=p['name'],amount=extra))
            self.log(f"{p['name']}: возврат неуравненной ставки {extra}")
        self.target=max((p['bet'] for p in self.players),default=0)
    def next_street(self):
        self.preactions.clear()
        self.refund_uncalled()
        self.street={'preflop':'flop','flop':'turn','turn':'river'}[self.street];self.deck.pop();self.board.extend(self.deck.pop() for _ in range(3 if self.street=='flop' else 1));self.target=0;self.minraise=self.bb;self.acted=set()
        for p in self.players:p['bet']=0;p['action']=''
        self.log({'flop':'Флоп','turn':'Тёрн','river':'Ривер'}[self.street]+' • '+ ' '.join(self.board))
    def set_preaction(self,p,mode,hand,street,target):
        require(hand==self.hand and street==self.street,'Раунд торговли уже сменился.')
        if mode=='cancel':
            self.preactions.pop(p['id'],None);return
        require(mode in ('check','fold','checkfold','call','checkcall','bet'),'Неизвестное преддействие.')
        i=self.players.index(p)
        require(self.street not in ('waiting','done') and self.runout_at is None and i in self.able() and i!=self.turn,'Преддействие недоступно — проверьте текущий ход.')
        require(type(target) is int and target==self.target,'Ставка изменилась. Выберите действие заново.')
        need=min(p['chips'],max(0,self.target-p['bet']))
        if mode in ('call','checkcall'):require(need>0,'Ставки для колла пока нет.')
        if mode=='bet':require(self.target==0 and i not in self.acted and p['chips']>=self.minraise,'Бет сейчас недоступен.')
        self.preactions[p['id']]=dict(mode=mode,hand=hand,street=street,target=target,call=need,bet=self.minraise)
    def execute_preaction(self):
        if self.turn is None:return
        p=self.players[self.turn];q=self.preactions.pop(p['id'],None)
        if not q or q['hand']!=self.hand or q['street']!=self.street or p.get('left') or p.get('away'):return
        mode=q['mode'];need=max(0,self.target-p['bet']);act=None;amount=0
        if mode=='fold':act='fold'
        elif mode=='check' and need==0:act='check'
        elif mode=='checkfold':act='check' if need==0 else 'fold'
        elif mode=='checkcall' and need==0:act='check'
        elif mode in ('call','checkcall') and need>0 and self.target==q['target'] and min(p['chips'],need)==q['call']:act='call'
        elif mode=='bet' and self.target==0 and self.turn not in self.acted and len(self.able())>1 and self.minraise==q['bet'] and p['chips']>=q['bet']:
            act='raise';amount=q['bet']
        if act:self.act(p,act,amount)
    def act(self,p,action,amount):
        i=self.players.index(p);require(self.turn==i and self.street not in ('waiting','done'),'Сейчас не ваш ход.')
        need=max(0,self.target-p['bet']);old=self.target
        if action=='fold':p['fold']=True;p['action']='Пас'
        elif action=='check':require(need==0,'Нужно уравнять ставку.');p['action']='Чек'
        elif action=='call':require(need>0,'Ставки нет — можно чек.');p['action']='Колл '+str(self.pay(i,need))
        elif action in ('raise','allin'):
            goal=p['bet']+p['chips'] if action=='allin' else int(amount)
            require(p['bet']<goal<=p['bet']+p['chips'],'Недостаточно фишек или неверная ставка.')
            if goal<=old:
                require(action=='allin','Рейз должен превышать текущую ставку.');self.pay(i,goal-p['bet']);p['action']='Олл-ин'
            else:
                require(i not in self.acted,'Повышение не открыто после неполного олл-ина.');require(len(self.able())>1,'Некому уравнивать повышение.');increase=goal-old;require(increase>=self.minraise or goal==p['bet']+p['chips'],f'Минимальный рейз до {old+self.minraise}.')
                self.pay(i,goal-p['bet']);self.target=goal
                if increase>=self.minraise:self.minraise=increase;self.acted=set()
                self.pending |= {j for j in self.able() if j!=i and self.players[j]['bet']<goal};p['action']=('Олл-ин ' if p['chips']==0 else 'Рейз до ')+str(goal)
        else:raise ValueError('Неизвестное действие.')
        self.preactions.pop(p['id'],None);self.acted.add(i);self.pending.discard(i);self.log(p['name']+': '+p['action']);self.advance(i)
    def finish(self,show):
        self.preactions.clear()
        self.refund_uncalled()
        live=self.live();require(bool(live),'Нет участников для выплаты.')
        scores={i:best(self.players[i]['cards']+self.board) for i in live} if show else {}
        payout=collections.Counter();self.pots=[];self.showdown={self.players[i]['id']:combo_name(score) for i,score in scores.items()};prev=0;layers=[]
        total=sum(p['total'] for p in self.players)
        for level in sorted({p['total'] for p in self.players if p['total']>0}):
            contributors=[i for i,p in enumerate(self.players) if p['total']>=level]
            width=level-prev;pot=width*len(contributors);prev=level
            eligible=tuple(i for i in contributors if i in live)
            if len(contributors)==1 and eligible:
                i=contributors[0];q=self.players[i];q['chips']+=pot
                self.returns.append(dict(id=q['id'],name=q['name'],amount=pot));self.log(f"{q['name']}: возврат {pot}");total-=pot;continue
            # Folded stakes remain dead money, not a prize or refund to a folded player.
            if not eligible:eligible=layers[-1][1] if layers else tuple(sorted(live))
            if layers and layers[-1][1]==eligible:layers[-1]=(layers[-1][0]+pot,eligible)
            else:layers.append((pot,eligible))
        for pot,eligible in layers:
            highest=max(scores[i] for i in eligible) if show else None
            winners=[i for i in eligible if not show or scores[i]==highest]
            winners.sort(key=lambda i:(i-self.dealer-1)%len(self.players));share,extra=divmod(pot,len(winners))
            awards=[]
            for j,i in enumerate(winners):
                amount=share+(j<extra)
                if not amount:continue
                payout[i]+=amount
                awards.append(dict(id=self.players[i]['id'],name=self.players[i]['name'],amount=amount,combo=self.showdown.get(self.players[i]['id'],''),cards=winning_five(self.board,self.players[i]['cards']) if show else [],score=list(scores[i]) if show else []))
            self.pots.append(dict(amount=pot,eligible=[self.players[i]['id'] for i in eligible],winners=awards,tied=len(winners)>1))
        assert sum(payout.values())==total
        self.last_pot=total
        for i,n in payout.items():self.players[i]['chips']+=n
        self.winners=[dict(id=self.players[i]['id'],name=self.players[i]['name'],amount=n,combo=combo_name(scores[i]) if i in scores else '') for i,n in payout.items() if n and i in live]
        self.result=' • '.join(f"{w['name']} +{w['amount']}"+(f" ({w['combo']})" if w['combo'] else '') for w in self.winners);self.log('Итог: '+self.result);self.street='done';self.turn=None;self.deadline=None;self.runout_at=None;self.pending=set();self.show=show
        # Keep enough public showdown detail to diagnose a disputed payout after auto-deal.
        # Folded/private cards must never be copied into the shared history.
        details=[dict(id=q['id'],name=q['name'],cards=list(q['cards']) if show and i in live else [],combo=self.showdown.get(q['id'],''),contributed=q['total'],won=payout[i],folded=q['fold']) for i,q in enumerate(self.players) if q['inhand']]
        self.history=(self.history+[dict(hand=self.hand,board=list(self.board),result=self.result,pot=total,returns=list(self.returns),pots=list(self.pots),showdown=dict(self.showdown),details=details)])[-30:]
        for p in self.players:p['bet']=0;p['total']=0
        self.schedule()
    def refill(self,p,amount=1000):
        require(self.street in ('waiting','done'),'Докупить можно только между раздачами.')
        require(p['chips']==0,'Докуп доступен только при нулевом стеке.')
        require(p['rebuy']<self.rebuy_limit,'Лимит докупов исчерпан.')
        require(type(amount) is int and 1<=amount<=1000,'Максимум 1000 фишек за докуп.')
        p['rebuy']+=1;p['chips']+=amount;self.log(p['name']+' докупил '+str(amount)+' игровых фишек');self.schedule()
    def leave(self,p):
        i=self.players.index(p);self.preactions.pop(p['id'],None);p['left']=True;self.log(p['name']+' покинул стол')
        if p['id']==self.host:self.host=next((q['id'] for q in self.players if not q.get('left')),None)
        if self.runout_at is None and self.street not in ('waiting','done') and i in self.live():
            if p['chips']>0:
                p['fold']=True;p['action']='Пас (выход)';self.pending.discard(i)
                if len(self.live())==1:self.finish(False)
                elif self.turn==i:self.advance(i)
        self.cleanup();self.schedule()
    def snapshot(self,p):
        i=self.players.index(p);turn=self.turn==i;need=min(p['chips'],max(0,self.target-p['bet']));reveal=self.runout_at is not None or self.street=='done' and getattr(self,'show',False)
        winning_cards={}
        if self.street=='done' and getattr(self,'show',False):
            for w in self.winners:
                q=next((x for x in self.players if x['id']==w['id']),None)
                if q and len(q['cards']+self.board)>=5:winning_cards[q['id']]=winning_five(self.board,q['cards'])
        return dict(version='9.1',turnSerial=self.turn_serial,preaction=self.preactions.get(p['id']),tablePhoto=self.table_photo_version,blindLevel=self.blind_level,blindHandsLeft=max(0,self.orbit_size-self.orbit_hands),runoutSeconds=max(0,self.runout_at-time.monotonic()) if self.runout_at is not None else None,runoutDuration=self.runout_delay() if self.runout_at is not None else None,pots=self.pots,showdown=self.showdown,returns=self.returns,winningCards=winning_cards,madeCards={i:made_cards(cards) for i,cards in winning_cards.items()},auto=self.auto,nextSeconds=max(0,self.auto_at-time.monotonic()) if self.auto_at is not None else None,settings=dict(stack=self.stack,bb=self.bb,sb=self.sb,turnTime=self.turn_time,rebuyLimit=self.rebuy_limit,rebuyAmount=1000,capacity=self.capacity,blindGrowth=self.blind_growth),chat=self.chat,history=self.history,runout=self.runout_at is not None,combo=combo(p['cards']+self.board) if p['cards'] and not p['fold'] else '',seconds=max(0,self.deadline-time.monotonic()) if self.deadline is not None else None,code=self.code,name=self.name,host=self.host,me=p['id'],hand=self.hand,street=self.street,board=self.board,pot=self.last_pot if self.street=='done' else sum(q['total'] for q in self.players),target=self.target,turn=self.players[self.turn]['id'] if self.turn is not None else None,dealer=self.players[self.dealer]['id'] if self.dealer>=0 else None,players=[{k:v for k,v in q.items() if k not in ('token','cards','seen','last_chat','last_reaction')}|{'cards':q['cards'] if q is p or (reveal and q['inhand'] and not q['fold']) or (self.street=='done' and q.get('shown')==self.hand) else ['??']*len(q['cards'])} for q in self.players],logs=self.logs,winners=self.winners,result=self.result,legal=dict(turn=turn,call=need,minraise=self.target+self.minraise,maxraise=p['bet']+p['chips'],raiseok=turn and i not in self.acted and len(self.able())>1 and p['bet']+p['chips']>self.target,allin=turn and (p['bet']+p['chips']<=self.target or i not in self.acted and len(self.able())>1)))
def audio_path(path):
    if not re.fullmatch(r'/(?:radio-(?:midnight|velvet|neon|sunset)|cover-[a-zA-Z0-9_-]{1,80})\.mp3',path):return None
    target=ROOT/path[1:]
    return target if target.is_file() else None

class Handler(BaseHTTPRequestHandler):
    def send(self,data,status=200,typ='application/json'):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.end_headers();self.wfile.write(data)
    def serve_audio(self,path,head=False):
        data=path.read_bytes();size=len(data);start,end=0,size-1;status=200
        requested=self.headers.get('Range')
        if requested:
            match=re.fullmatch(r'bytes=(\d*)-(\d*)',requested.strip())
            if match and (match[1] or match[2]):
                if match[1]:start=int(match[1]);end=min(end,int(match[2])) if match[2] else end
                else:start=max(0,size-int(match[2]))
            else:start=size
            if start>=size or start>end:
                self.send_response(416);self.send_header('Content-Range',f'bytes */{size}');self.send_header('Content-Length','0');self.end_headers();return
            status=206
        self.send_response(status);self.send_header('Content-Type','audio/mpeg');self.send_header('Accept-Ranges','bytes');self.send_header('Content-Length',str(end-start+1));self.send_header('Cache-Control','public, max-age=3600');self.send_header('X-Content-Type-Options','nosniff')
        if status==206:self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
        self.end_headers()
        if not head:
            try:self.wfile.write(data[start:end+1])
            except (BrokenPipeError,ConnectionResetError):pass
    def do_HEAD(self):
        path=urlparse(self.path).path
        if audio_path(path):self.serve_audio(audio_path(path),head=True)
        else:self.send_response(404);self.send_header('Content-Length','0');self.end_headers()
    def do_GET(self):
        u=urlparse(self.path)
        if u.path=='/api/state':
            try:
                a=parse_qs(u.query);code=a.get('code',[''])[0];token=self.headers.get('X-Session-Token','')
                with LOCK:r=ROOMS.get(code);require(r,'Комната не найдена.');p=r.auth(token);r.expire();self.send(r.snapshot(p))
            except ValueError as e:self.send({'error':str(e)},400)
        elif u.path.startswith('/table-photo/'):
            parts=u.path.split('/')
            with LOCK:
                r=ROOMS.get(parts[2]) if len(parts)==4 else None
                data=r.table_photo if r and parts[3]==str(r.table_photo_version) else None
            if data:self.send(data,typ='image/jpeg')
            else:self.send({'error':'Not found'},404)
        elif u.path.startswith('/avatar/'):

            parts=u.path.split('/')
            with LOCK:
                r=ROOMS.get(parts[2]) if len(parts)==5 else None
                data=r.avatars.get(parts[3]) if r else None
            if data and parts[4]==str(data[0]):self.send(data[1],typ='image/jpeg')
            else:self.send({'error':'Not found'},404)
        elif audio_path(u.path):
            self.serve_audio(audio_path(u.path))
        elif u.path=='/radio-playlist.json':
            self.send((ROOT/'radio-playlist.json').read_bytes())
        elif u.path=='/api/version':
            self.send({'version':'9.1'})
        elif u.path=='/radio.js':
            self.send((ROOT/'radio.js').read_bytes(),typ='text/javascript; charset=utf-8')
        elif u.path in ('/','/index.html','/style.css','/app.js'):
            file='index.html' if u.path=='/' else u.path[1:];typ={'html':'text/html; charset=utf-8','css':'text/css; charset=utf-8','js':'text/javascript; charset=utf-8'}[file.split('.')[-1]];self.send((ROOT/file).read_bytes(),typ=typ)
        else:self.send({'error':'Not found'},404)
    def do_POST(self):
        try:
            length=int(self.headers.get('Content-Length','0'));require(0<length<=(700000 if self.path=='/api/table-photo' else 180000 if self.path=='/api/avatar' else 8192),'Слишком большой запрос.');a=json.loads(self.rfile.read(length));require(isinstance(a,dict),'Неверный запрос.')
            with LOCK:
                if self.path=='/api/create':
                    code=secrets.token_hex(3).upper()
                    while code in ROOMS:code=secrets.token_hex(3).upper()
                    r=Room(code,str(a.get('room','Приватный стол'))[:40],a.get('settings'));r.set_password(str(a.get('password',''))[:64]);p=r.join(str(a.get('name','')));ROOMS[code]=r;self.send({'code':code,'token':p['token']});return
                r=ROOMS.get(str(a.get('code','')).upper());require(r,'Комната не найдена.')
                if self.path=='/api/join':r.check_password(str(a.get('password',''))[:64]);p=r.join(str(a.get('name','')));self.send({'code':r.code,'token':p['token']});return
                p=r.auth(a.get('token',''));r.expire()
                if self.path=='/api/leave':
                    r.leave(p)
                    if not r.host:ROOMS.pop(r.code,None)
                    self.send({'ok':True});return
                if self.path=='/api/start':r.start(p)
                elif self.path=='/api/act':
                    require(a.get('hand')==r.hand and a.get('turnSerial')==r.turn_serial,'Ход уже сменился.');r.act(p,a.get('action'),a.get('amount',0))
                elif self.path=='/api/preaction':r.set_preaction(p,a.get('mode'),a.get('hand'),a.get('street'),a.get('target'))
                elif self.path=='/api/auto':
                    require(p['id']==r.host,'Только хозяин стола.');r.auto=bool(a.get('enabled'));r.schedule()
                elif self.path=='/api/timebank':
                    require(r.turn==r.players.index(p) and p['timebank']>0,'Таймбанк недоступен.');extra=min(15,p['timebank']);p['timebank']-=extra;r.deadline+=extra
                elif self.path=='/api/show':
                    require(r.street=='done' and p['cards'],'Нет карт для показа.');p['shown']=r.hand
                elif self.path=='/api/reaction':
                    now=time.monotonic();emoji=a.get('emoji');require(emoji in REACTIONS,'Неизвестная реакция.');require(now-p.get('last_reaction',-100)>2,'Подождите немного.');p['last_reaction']=now;p['reaction']={'emoji':emoji,'until':time.time()+4}
                elif self.path=='/api/chat':
                    now=time.monotonic();msg=str(a.get('message','')).strip();require(0<len(msg)<=200,'Сообщение: от 1 до 200 символов.');require(now-p.get('last_chat',-100)>1,'Подождите немного.');p['last_chat']=now;r.chat=(r.chat+[dict(id=secrets.token_hex(4),name=p['name'],message=msg)])[-50:]
                elif self.path=='/api/table-photo':r.set_table_photo(p,a.get('image',''))
                elif self.path=='/api/avatar':
                    raw=a.get('image','');require(isinstance(raw,str),'Неверное фото.')
                    if not raw:r.avatars.pop(p['id'],None);p['avatar']=0
                    else:
                        try:data=base64.b64decode(raw,validate=True)
                        except Exception:raise ValueError('Неверное фото.')
                        require(4<len(data)<=100000 and data.startswith(b'\xff\xd8') and data.endswith(b'\xff\xd9'),'Допускается JPEG до 100 КБ.');p['avatar']=secrets.randbelow(10**9)+1;r.avatars[p['id']]=(p['avatar'],data)
                elif self.path=='/api/refill':
                    r.refill(p,a.get('amount',1000))
                else:raise ValueError('Неизвестный запрос.')
                self.send(r.snapshot(p))
        except (ValueError,TypeError,KeyError) as e:self.send({'error':str(e)},400)
    def log_message(self,fmt,*args):
        if not self.path.startswith('/api/state'):super().log_message(fmt,*args)
def tick():
    while True:
        time.sleep(.25)
        with LOCK:
            for code,r in list(ROOMS.items()):
                if time.monotonic()-r.last_seen>7200:ROOMS.pop(code,None);continue
                try:r.expire()
                except Exception as e:print('Room tick:',type(e).__name__,str(e),flush=True)
if __name__=='__main__':
    threading.Thread(target=tick,daemon=True).start()
    port=int(os.environ.get('PORT',sys.argv[1] if len(sys.argv)>1 else '8000'));print(f'TRAHANIE IVANA: http://localhost:{port}',flush=True);ThreadingHTTPServer(('0.0.0.0',port),Handler).serve_forever()
