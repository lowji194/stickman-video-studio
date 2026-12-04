"""Reusable flat illustrated environments; normalized geometry, independent of topic."""
from PIL import Image,ImageDraw
from cartoon_set_detail import decorate
LOCATIONS=('bedroom','recruitment','transport','workroom','support','shop','hospital','bank','classroom','cafe')
def location(kind,w,h):
    # Draw at 2x on a native-aspect virtual canvas to avoid stretched objects.
    S=2; W=w*S; H=h*S; k=min(W/960,H/350)
    im=Image.new('RGB',(W,H),'#E5E9EC');d=ImageDraw.Draw(im)
    floor=int(H*.76)
    d.rectangle((0,floor,W,H),fill='#CEC5BA')
    d.line((0,floor,W,floor),fill='#B0A89D',width=max(2,round(k*2)))
    def xy(x,y):return (round(x*W),round(y*H))
    def rect(x,y,a,b,fill,edge='#A0AFBC',r=5):
        d.rounded_rectangle((*xy(x,y),*xy(a,b)),radius=max(0,round(r*k)),fill=fill,outline=edge,width=max(2,round(k*1.5)))
    def line(points,c='#8495A2',width=2):
        d.line([xy(*p) for p in points],fill=c,width=max(2,round(k*width)),joint='curve')
    def ellipse(x,y,a,b,c):d.ellipse((*xy(x,y),*xy(a,b)),fill=c)
    def window(x,y,a,b):
        rect(x,y,a,b,'#BBD8E7')
        line([((x+a)/2,y),((x+a)/2,b)],'#F6FAFC',5)
        line([(x,(y+b)/2),(a,(y+b)/2)],'#F6FAFC',5)
    def desk(x,y,a):
        rect(x,y,a,y+.045,'#C4A788','#A79079')
        for q in (x+.025,a-.045):rect(q,y+.045,q+.02,.77,'#AA9581',r=1)
    def monitor(x,y,a,b):
        rect(x,y,a,b,'#596879','#526170')
        rect(x+.009,y+.016,a-.009,b-.018,'#D8E9F0',None,2)
        line([((x+a)/2,b),((x+a)/2,b+.035)],'#596879',4)
        line([((x+a)/2-.025,b+.035),((x+a)/2+.025,b+.035)],'#596879',4)
    if kind=='bedroom':
        d.rectangle((0,0,W,floor),fill='#F2E9DE');window(.08,.12,.35,.49)
        rect(.62,.36,.91,.72,'#C5A78B','#AD947A')
        rect(.59,.48,.91,.65,'#F6F1E9','#C0B5A8')
        rect(.61,.47,.70,.56,'#FDFBF5','#D0C8BC')
        rect(.71,.50,.91,.66,'#A8C5D2','#8AAAB9')
        rect(.13,.58,.25,.75,'#C4A788')
    elif kind=='transport':
        d.rectangle((0,0,W,floor),fill='#D4E6E9')
        for i in range(7):
            x=i/7;rect(x,.27+(i%3)*.05,x+.13,.75,'#AEC3CA',None,0)
        d.rectangle((0,int(H*.65),W,H),fill='#8E9BA5')
        line([(0,.88),(1,.88)],'#E6E1CB',4)
        rect(.48,.27,.94,.68,'#C0D0DB','#8399A8',15)
        for i in range(4):rect(.51+i*.095,.32,.59+i*.095,.49,'#6E94A9','#7899AA')
        rect(.86,.51,.93,.63,'#B5C6CF')
        for x in (.56,.84):ellipse(x,.62,x+.055,.77,'#53606C');ellipse(x+.014,.65,x+.041,.73,'#AEB8BE')
    elif kind=='workroom':
        d.rectangle((0,0,W,floor),fill='#BCC8D0')
        for i in range(3):
            x=.07+i*.31
            desk(x,.60,x+.24);monitor(x+.055,.35,x+.185,.55)
        rect(.80,.08,.95,.32,'#9EAFBA','#8598A5')
        for i in range(4):line([(.81+i*.035,.09),(.81+i*.035,.31)],'#6B8290',4)
    elif kind=='recruitment':
        d.rectangle((0,0,W,floor),fill='#E9E7DE')
        rect(.06,.08,.36,.36,'#FBF9F2');line([(.09,.15),(.32,.15)],'#B2C0C5',3)
        for j in range(3):line([(.10,.21+j*.045),(.29,.21+j*.045)],'#B2C0C5',2)
        window(.65,.09,.93,.43);desk(.61,.60,.92);monitor(.73,.40,.85,.55)
    elif kind=='support':
        window(.07,.10,.34,.44);rect(.66,.13,.92,.48,'#F5F8FA')
        for j in range(4):line([(.69,.19+j*.064),(.89,.19+j*.064)],'#A5B7C4',3)
        desk(.63,.60,.93);monitor(.72,.42,.83,.56)
    elif kind=='shop':
        for i in range(3):
            x=.08+i*.30;rect(x,.14,x+.23,.68,'#DFD7CA','#B7AB9C')
            for j in range(3):
                y=.27+j*.15;line([(x+.01,y),(x+.22,y)],'#AD9A82',4)
                for z in range(4):rect(x+.025+z*.048,y-.08,x+.06+z*.048,y-.01,['#B6D4C4','#E4C0A1','#C1CEDD'][z%3],None)
    elif kind=='hospital':
        d.rectangle((0,0,W,floor),fill='#E2EDEB');window(.08,.12,.34,.42)
        rect(.65,.29,.91,.65,'#D9E6E7');rect(.60,.49,.93,.65,'#FAFCFC');rect(.62,.47,.72,.54,'#F4F8FA')
        for x in (.63,.88):line([(x,.65),(x,.77)],'#879DA4',5)
        rect(.83,.10,.91,.22,'#F6F9F8');line([(.87,.12),(.87,.20)],'#82B8AA',7);line([(.845,.16),(.895,.16)],'#82B8AA',7)
    elif kind=='bank':
        rect(.06,.17,.94,.52,'#DCE7EF')
        for x in (.32,.63):line([(x,.17),(x,.52)],'#9FB2BF',4)
        rect(.06,.53,.94,.67,'#B5C4CE','#95A8B4')
        for x in (.16,.48,.79):monitor(x,.32,x+.10,.47)
    elif kind=='classroom':
        rect(.10,.10,.90,.46,'#719387','#657F76')
        for x in (.09,.38,.67):desk(x,.62,x+.23)
    elif kind=='cafe':
        window(.08,.10,.36,.43);rect(.67,.16,.93,.59,'#DDC7AF','#BBA58C')
        for y in (.30,.45):line([(.68,y),(.92,y)],'#AC957C',3)
        for x in (.14,.69):
            ellipse(x,.58,x+.16,.65,'#C0A68B');line([(x+.08,.63),(x+.08,.77)],'#A58D76',6)
    return decorate(im,kind).resize((w,h),Image.Resampling.LANCZOS)
