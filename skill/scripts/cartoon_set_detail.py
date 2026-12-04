"""Reusable environmental finishing layer and in-scene close-up interfaces."""
from PIL import Image,ImageDraw
def decorate(im,kind):
    w,h=im.size;d=ImageDraw.Draw(im)
    def pt(x,y):return (int(w*x),int(h*y))
    def rect(x,y,a,b,fill,edge=None,r=5):
        d.rounded_rectangle((*pt(x,y),*pt(a,b)),radius=max(1,int(h*r/350)),fill=fill,outline=edge,width=max(1,h//350))
    def line(points,fill,width=1):d.line([pt(*p) for p in points],fill=fill,width=max(1,int(h*width/350)),joint='curve')
    def ell(x,y,a,b,c):d.ellipse((*pt(x,y),*pt(a,b)),fill=c)
    if kind=='plain':return im
    if kind=='transport':
        # foreground road, lane markings, distant trees and road sign
        for x in (.04,.18,.32):
            rect(x,.49,x+.012,.65,'#87998C');ell(x-.025,.41,x+.038,.53,'#8CAEA1')
        for x in (.05,.29,.53,.77):rect(x,.93,x+.12,.944,'#E6DEC5',r=1)
        rect(.38,.34,.389,.65,'#718795');rect(.34,.31,.43,.39,'#E8F0EF','#859BA4')
        line([(.36,.35),(.41,.35)],'#6A8B8D',3)
    else:
        # baseboard, floor perspective, architectural trim, recessed lighting
        rect(0,.746,1,.762,'#AFA69A',r=1)
        for x in (-.4,-.1,.2,.5,.8,1.1,1.4):line([(.5+(x-.5)*.27,.765),(x,1)],'#B7ADA1',1)
        for y in (.84,.95):line([(0,y),(1,y)],'#B7ADA1',1)
        rect(0,0,1,.022,'#BFC7C9',r=1)
        for x in (.21,.53,.84):rect(x,.025,x+.11,.049,'#F5F3E6','#CBD1D0',r=3)
        # Wall clock
        ell(.46,.10,.505,.21,'#ADB9C0');ell(.464,.105,.501,.205,'#F8F7F0')
        line([(.483,.119),(.483,.157),(.494,.167)],'#637782',2)
        if kind in ('bedroom','home','support','recruitment','office','meeting','workroom','bank'):
            # Curtains on window edges or shelves, books, a plant and furniture details.
            if kind in ('bedroom','home','support','office','meeting'):
                for x in (.075,.35):rect(x,.10,x+.025,.51,'#B1C4CA',r=4)
            if kind=='bedroom':
                rect(.105,.56,.25,.59,'#9D8C78')
                for y in (.61,.68):line([(.145,y),(.21,y)],'#998777',2)
                rect(.18,.48,.19,.57,'#7D9398');rect(.15,.45,.22,.50,'#E9D6AE')
                line([(.72,.53),(.89,.53)],'#7FA5B5',2);line([(.73,.58),(.9,.58)],'#7FA5B5',2)
            if kind in ('recruitment','support','workroom','office','meeting','bank'):
                for x in (.69,.77,.85):
                    rect(x,.61,x+.035,.63,'#F6F1E4','#B5B6B0')
                if kind=='workroom':
                    for x in (.07,.38,.69):
                        rect(x+.03,.57,x+.20,.59,'#738A9B',r=2)
                        rect(x+.06,.67,x+.18,.72,'#8497A2',r=4)
                        for a in (.04,.19):line([(x+a,.71),(x+a,.77)],'#677C89',3)
                        for j in range(3):line([(x+.071,.39+j*.037),(x+.17,.39+j*.037)],'#98B7C5',2)
        if kind=='shop':
            for x in (.08,.38,.68):
                for j in range(3):
                    for z in range(4):
                        xx=x+.03+z*.048;yy=.27+j*.15
                        rect(xx,yy-.037,xx+.022,yy-.019,'#FAF2D8',r=1)
            rect(.77,.67,.96,.80,'#AAB6BD','#8798A0')
            rect(.82,.61,.90,.68,'#63798A');rect(.83,.62,.89,.66,'#E4EDEA')
        # planter adds a foreground anchor, kept at frame edge
        rect(.02,.66,.06,.78,'#B99F85','#9D8773')
        for x,y in ((.012,.58),(.044,.55),(.068,.60)):
            line([(.04,.68),(x+.012,y+.03)],'#739B85',3);ell(x,y,x+.025,y+.06,'#8EAE98')
    return im

def interface_panel(kind,title,rows,w,h,font):
    """Generic diegetic insert: phone messages, order receipt or checklist."""
    S=2; W=w*S; H=h*S
    im=Image.new('RGBA',(W,H));d=ImageDraw.Draw(im)
    edge='#263447';paper='#F8FBFC'
    d.rounded_rectangle((3,3,W-4,H-4),radius=int(W*.045),fill=paper,outline=edge,width=max(4,W//110))
    d.rounded_rectangle((5,5,W-6,int(H*.23)),radius=int(W*.035),fill=edge)
    def fit(s,lim,sz,bold):
        f=font(sz,bold)
        while d.textlength(s,font=f)>lim and sz>18:sz-=2;f=font(sz,bold)
        return f
    f=fit(title,W*.88,int(min(W*.077,H*.10)),True)
    d.text((W*.5,H*.115),title,font=f,fill='white',anchor='mm')
    for i,row in enumerate(rows[:4]):
        y=H*(.29+i*.155)
        col='#DCEAE5' if kind=='chat' and i%2 else '#E7EDF4'
        d.rounded_rectangle((int(W*.07),int(y),int(W*.93),int(y+H*.125)),radius=int(W*.025),fill=col)
        f=fit(row,W*.79,int(min(W*.057,H*.074)),False)
        d.text((W*.5,y+H*.061),row,font=f,fill=edge,anchor='mm')
    return im.resize((w,h),Image.Resampling.LANCZOS)
