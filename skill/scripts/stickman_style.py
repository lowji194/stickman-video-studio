"""Data-driven, original stick-figure storytelling styles (no mascot or image AI)."""
import math

MOODS = ("happy", "sad", "neutral", "surprised", "angry", "worried", "thinking",
         "confused", "suspicious", "scared", "tired", "bored", "excited", "proud",
         "embarrassed", "crying", "laughing", "relieved", "determined", "disappointed")
# arm presets are independent of legs; keep existing seven legacy choices.
ARM_POSES = {
    "chin": ((-.19,.12),(-.065,-.075)),
    "head": ((-.22,-.025),(-.12,-.18)),
    "chest": ((-.12,.10),(-.015,.10)),
    "cross": ((-.16,.16),(.045,.125)),
    "reach": ((-.20,.06),(-.32,.04)),
    "stop": ((-.17,.10),(-.20,-.10)),
    "carry": ((-.14,.13),(-.10,.09)),
    "type": ((-.12,.16),(-.21,.17)),
    "back": ((-.10,.13),(-.04,.25)),
    "pocket": ((-.10,.11),(-.04,.20)),
}
# (left arm, right arm, leg stance)
POSES = {
    "stand":("down","down","stand"), "walk":("forward","back","stride"),
    "run":("up","forward","stride"), "sit":("down","hips","sit"),
    "kneel":("down","chest","kneel"), "crouch":("down","down","crouch"),
    "lean":("hips","down","lean"), "think":("cross","chin","stand"),
    "phone":("down","forward","stand"), "read":("carry","forward","stand"),
    "type":("type","type","sit"), "point_left":("point","down","stand"),
    "point_right":("down","point","stand"), "wave":("down","wave","stand"),
    "celebrate":("up","up","wide"), "panic":("head","head","wide"),
    "shrug":("shrug","shrug","stand"), "hands_hips":("hips","hips","wide"),
    "arms_crossed":("cross","cross","stand"), "hand_chest":("chest","down","stand"),
    "stop":("stop","down","wide"), "handshake":("down","reach","lean"),
    "give":("carry","reach","stand"), "receive":("reach","carry","stand"),
    "carry":("carry","carry","stand"), "push":("reach","reach","lean"),
    "pull":("carry","carry","stride"), "listen":("head","down","stand"),
    "apologize":("chest","chest","stand"), "exhausted":("back","down","crouch"),
    "pockets":("pocket","pocket","stand"), "hide":("head","chest","kneel"),
}
HAIR = ("none","short","side_part","curly","bob","long","bun","bald")
MOTIONS = ("idle","blink","nod","shake","breathe","walk","run","wave","point",
           "think","type","talk","laugh","cry","shock","bounce","sit_down","stand_up",
           "reach","give","receive","shrug","look_phone")
# All motion begins only after the pencil has completed the element.
def motion_spec(spec, elapsed):
    out = dict(spec)
    t = min(max(0., elapsed), 300.)
    # Cues are seconds after drawing is complete, never wall-clock time.
    origin=0.
    for frame in sorted(spec.get("keyframes",[]),key=lambda f:f.get("at",0)):
        if frame["at"]>t: break
        for k in ("mood","pose","motion","prop"):
            if k in frame: out[k]=frame[k]
        origin=float(frame["at"])
    motion=out.get("motion")
    t-=origin
    phase = 2 * math.pi * t
    H = float(spec.get("h", 300))
    envelope = min(1., t * 5.)
    sine = math.sin(phase) * envelope
    if motion in ("walk","run"):
        out["_stride"] = math.sin(phase * (1.8 if motion=="run" else 1.1)) * envelope
        out["_arm_swing"] = out["_stride"]
        if "travel" in spec:
            distance=max(-H*.25,min(H*.25,float(spec["travel"])))
            out["x"]=float(spec.get("x",540))+distance*min(1,t/2)
        out["y"] = float(spec.get("y",0)) - abs(out["_stride"]) * H * .018
    elif motion in ("nod","shake","think","look_phone"):
        out["_head_dx"] = sine * H * (.018 if motion=="shake" else .006)
        out["_head_dy"] = sine * H * (.012 if motion=="nod" else .004)
    elif motion in ("wave","point","reach","give","receive","shrug","type"):
        out["_gesture"] = sine * (.65 if motion=="type" else 1.)
        if motion=="wave": out["arms"]="wave"; out.pop("pose",None)
    elif motion in ("sit_down","stand_up"):
        f = min(1.,t/0.8)
        if motion=="stand_up": f=1-f
        out["_sit"] = f
    elif motion in ("shock","bounce","laugh","cry","breathe","idle"):
        out["y"]=float(spec.get("y",0)) - abs(sine)*H*(.025 if motion in ("shock","bounce") else .008)
    if motion in ("talk","laugh","cry"): out["_mouth_open"] = (math.sin(phase*2.6)>.05)
    if motion in ("blink","idle","breathe","think","look_phone","talk"):
        out["_blink"] = t % 3.2 > 3.04
    return out

SCENES = {
 "office":("office-desk","calendar","potted-plant"), "bedroom":("bed","alarm-clock","window"),
 "living-room":("sofa","television","potted-plant"), "kitchen":("fridge","kitchen-stove","rice-cooker"),
 "bank":("bank-building","atm-machine","credit-card"), "shop":("shopping-cart","shopping-bag","price-tag"),
 "supermarket":("shopping-cart","fruit-basket","receipt"), "street":("car","traffic-light","tree"),
 "cafe":("table-chair","coffee-cup","potted-plant"), "restaurant":("table-chair","pho-bowl","receipt"),
 "school":("school","chalkboard","books-stack"), "hospital":("hospital-building","heart-pulse","pill-capsule"),
 "gym":("dumbbell","running-shoe","water-bottle"), "bus-stop":("bus","signpost","clock"),
 "airport":("airplane","suitcase","passport"), "station":("train","suitcase","clock"),
 "market":("street-food-cart","fruit-basket","shopping-bag"), "park":("tree","bicycle","flower"),
 "beach":("sea-waves","sun","suitcase"), "home-office":("laptop","desk-lamp","books-stack"),
 "interview":("meeting-table","briefcase","document"), "meeting":("meeting-table","whiteboard-easel","clock"),
 "factory":("gear","power-drill","building"), "warehouse":("folder","shopping-bag","clipboard"),
 "delivery":("motorbike","shopping-bag","location-pin"), "hotel":("bed","key","suitcase"),
 "phone-shop":("smartphone","price-tag","credit-card"), "loan-office":("calculator","document","money-stack"),
 "online-shopping":("laptop","shopping-cart","credit-card"), "night-home":("moon-stars","window","sofa"),
 "classroom":("chalkboard","school-bag","books-open"), "repair-shop":("power-drill","gear","motorbike"),
}
# Names not present upstream are resolved to suitable existing vector objects.
ALIASES = {"clock":"wall-clock","building":"apartment-building"}
def scene_items(name):
    return tuple(ALIASES.get(x,x) for x in SCENES[name])
