"""Illustrative occupation presets, not official rank or identity reproductions."""
import math
COSTUMES={
 'police_vn':dict(shirt='#64875A',dark='#42643F',pants='#536D48',outfit='uniform',hat='police',trim='#B43636'),
 'military_vn':dict(shirt='#788052',dark='#555F3B',pants='#596343',outfit='uniform',hat='military',trim='#A54836'),
 'shipper':dict(shirt='#D68B39',dark='#A25A27',pants='#40515D',outfit='delivery',hat='delivery'),
 'bank_staff':dict(shirt='#334D71',dark='#233B59',pants='#354153',outfit='suit',badge=True),
 'office_staff':dict(shirt='#D9E5ED',dark='#7D99AD',pants='#4D5C70',outfit='shirt',badge=True),
 'teacher':dict(shirt='#B3A0C8',dark='#82709C',pants='#514A63',outfit='cardigan',glasses=True),
 'medical_staff':dict(shirt='#8CBAB4',dark='#548E88',pants='#527B78',outfit='scrubs',badge=True),
 'official_support':dict(shirt='#BBCEDB',dark='#839DAF',pants='#475C70',outfit='shirt',badge=True),
}
ROLE_LABELS={'police_vn':'Công an Việt Nam (minh họa)','military_vn':'Bộ đội Việt Nam (minh họa)','shipper':'Nhân viên giao hàng','bank_staff':'Nhân viên ngân hàng','office_staff':'Nhân viên công ty','teacher':'Giáo viên','medical_staff':'Nhân viên y tế','official_support':'Cán bộ hỗ trợ dân sự','doctor':'Bác sĩ','officer':'Cán bộ chung'}
def preset_roles():
    base=dict(hair='#35343B',skin='#F2C8A9',hair_style='short')
    return {name:dict(base,**c) for name,c in COSTUMES.items()}

def draw_hat(p,kind,curve):
    if kind in ('police','military'):
        green='#436243' if kind=='police' else '#67734A'
        p.path(curve((28,73),(12,24),(67,4),(142,6))+curve((142,6),(220,1),(270,29),(251,72))[1:],green,w=5)
        p.rr((37,60,244,86),7,'#AD3637' if kind=='police' else '#846640','#252731',3)
        p.path(curve((39,82),(76,108),(204,108),(243,82))+[(243,79),(39,79)],'#293737',w=4)
        p.ellipse((126,38,157,69),'#B93F37','#E4C16C',3)
        # stylized badge, intentionally no rank insignia.
        points=[]
        for i in range(10):
            a=-math.pi/2+i*math.pi/5;r=10 if i%2==0 else 4.5
            points.append((141.5+r*math.cos(a),53.5+r*math.sin(a)))
        p.path(points,'#F2D07D',None)
    elif kind=='delivery':
        p.path(curve((33,82),(27,21),(81,7),(143,12))+curve((143,12),(222,9),(246,39),(244,82))[1:],'#D68B39',w=5)
        p.path(curve((48,82),(109,67),(222,69),(257,87))+curve((257,87),(221,108),(98,103),(48,82))[1:],'#A25A27',w=4)

def draw_details(p,c):
    if c.get('trim'):
        for x in (136,224):p.rr((x-12,259,x+12,270),3,c['trim'],'#E1BD66',2)
        for points in ([(151,250),(167,263),(151,278),(142,264)],[(209,250),(193,263),(209,278),(218,264)]):p.path(points,c['trim'],'#E1BD66',2)
        for y in (306,342,378,414):p.ellipse((176,y-3,182,y+3),'#E6C273',None)
        p.rr((123,302,154,332),3,c['shirt'],c['dark'],2)
    if c.get('badge'):
        p.rr((207,298,233,319),2,'#F2F3EE',c['dark'],2)
        p.line([(212,305),(229,305)],c['dark'],2)
    if c.get('outfit')=='delivery':
        p.line([(119,348),(241,348)],'#F1C77C',5)
    if c.get('outfit')=='scrubs':
        p.line([(157,248),(180,281),(204,248)],c['dark'],4)
