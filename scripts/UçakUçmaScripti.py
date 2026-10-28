import math, os
import numpy as np
import omni.usd, omni.kit.app, omni.timeline
import omni.replicator.core as rep
from pxr import UsdGeom, Gf, Usd
from omni.kit.viewport.utility import get_active_viewport
try:
    from isaacsim.core.prims import SingleXFormPrim
except ImportError:
    from omni.isaac.core.prims import XFormPrim as SingleXFormPrim

# ================== AYARLAR ==================
UAV_PATH     = "/World/sabit_kanat_iha"
ALTITUDE     = 120.0     # m (z = 0 arazi seviyesi)
SPEED        = 25.0      # m/s
NOSE_YAW_DEG = 180       # burnun başlangıçta baktığı yön: 0=+X, 90=+Y, 180=-X, -90=-Y
DISTANCE     = 30.0      # takip kamerası uçağın kaç metre arkasında
HEIGHT       = 8.0       # takip kamerası uçağın kaç metre üstünde
TURN_RATE    = 60.0      # derece/saniye (köşelerde dönüş hızı)
SENSOR_DIST  = 1.37      # kamera ve lidar uçak merkezinin kaç metre altında
CAM_ROLL_DEG = 0.0       # alt kamera görüntüsü yana/ters dönükse 90, 180, -90 dene
RECORD       = True      # kamera + lidar kaydı (kasıyorsa False yap)
SAVE_EVERY   = 30        # kaç karede bir kayıt
import time
OUT = os.path.expanduser("~/isaacSim_RealWorld/data/uav_capture") + "/" + time.strftime("%Y%m%d_%H%M%S")

ROUTE_LATLON = [  (40.74457497660049, 30.3308095670235),   # <-- Sakarya Üniversitesi
    (40.74372236340618, 30.277944433373055),
    (40.73960922184365, 30.256978250670283),
    (40.7359213614441, 30.235450473787964),
    (40.73379365667841, 30.227588155274425),
    (40.73194959084025, 30.20231641719519),
    (40.724714685159036, 30.1646896071661),
    (40.72060036838616, 30.143161830283788),
    (40.70953301308366, 30.146718593420864),
    (40.70770363775171, 30.174479591721656),
    (40.70162820661826, 30.208651343262417),
    (40.699602939751635, 30.234920181580403),
    (40.6931047928621, 30.269982402216687),
    (40.691105919032324, 30.289962077483793),
    (40.70379723716545, 30.32078735999254),
    (40.718807016119435, 30.330381983985436),
    (40.73180244141685, 30.339772467042323),
    (40.73721645301446, 30.33793519861815),
    (40.74457497660049, 30.3308095670235),]
# =============================================

stage = omni.usd.get_context().get_stage()
prim = stage.GetPrimAtPath(UAV_PATH)
assert prim.IsValid(), f"{UAV_PATH} bulunamadı"

# --- Eski abonelikleri kapat ---
for name in ("_chase_sub", "_heading_sub", "_follow_sub", "_flight_sub"):
    s = globals().get(name)
    if s is not None:
        s.unsubscribe()
        globals()[name] = None

# --- Georeference origin'i sahneden oku ---
g = stage.GetPrimAtPath("/CesiumGeoreference")
assert g.IsValid(), "/CesiumGeoreference bulunamadı"
ORIGIN_LAT = g.GetAttribute("cesium:georeferenceOrigin:latitude").Get()
ORIGIN_LON = g.GetAttribute("cesium:georeferenceOrigin:longitude").Get()

def latlon_to_xy(lat, lon):
    R = 6378137.0
    return (math.radians(lon - ORIGIN_LON) * R * math.cos(math.radians(ORIGIN_LAT)),
            math.radians(lat - ORIGIN_LAT) * R)

if ROUTE_LATLON:
    pts = [latlon_to_xy(a, b) for a, b in ROUTE_LATLON]
else:
    pts = [(0, 0), (800, 0), (800, 800), (0, 800), (0, 0)]
    print("ROUTE_LATLON boş: 800 m'lik test turu uçulacak")
wp = [np.array([x, y, ALTITUDE], dtype=float) for x, y in pts]
total = sum(np.linalg.norm(wp[i + 1] - wp[i]) for i in range(len(wp) - 1))
print(f"Rota: {total/1000:.1f} km, tahmini süre: {total/SPEED/60:.1f} dk")

# --- Başlangıç yönelimi (oturum boyunca bir kez saklanır) ---
m = UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
sc = [m.GetRow3(i).GetLength() for i in range(3)]
if any(abs(v - 1) > 0.01 for v in sc):
    print("UYARI: UAV dünya ölçeği 1 değil:", sc)
if "_uav_q0" not in globals():
    _uav_q0 = m.RemoveScaleShear().ExtractRotationQuat()
q0 = _uav_q0
R0 = Gf.Matrix4d(1)
R0.SetRotate(q0)
R0_inv = R0.GetInverse()

phi0 = math.radians(NOSE_YAW_DEG)
nose_world = Gf.Vec3d(math.cos(phi0), math.sin(phi0), 0)

# --- Takip kamerası: UAV'nin alt prim'i ---
CAM_PATH = UAV_PATH + "/ChaseCam"
w = nose_world * (-DISTANCE) + Gf.Vec3d(0, 0, HEIGHT)
eye_local = R0_inv.TransformDir(w)
up_local = R0_inv.TransformDir(Gf.Vec3d(0, 0, 1))
cam = UsdGeom.Camera.Define(stage, CAM_PATH)
cam.GetClippingRangeAttr().Set(Gf.Vec2f(0.1, 20000.0))
xf = UsdGeom.Xformable(cam)
xf.ClearXformOpOrder()
cam_op = xf.AddTransformOp()
cam_op.Set(Gf.Matrix4d().SetLookAt(eye_local, Gf.Vec3d(0, 0, 0), up_local).GetInverse())
get_active_viewport().camera_path = CAM_PATH

# ============ YENİ: Kamera ve lidarı aşağı bakacak şekilde yerleştir ============
try:
    d = R0_inv.TransformDir(Gf.Vec3d(0, 0, -1)).GetNormalized()   # dünyadaki "aşağı", uçağın yerel ekseninde
    print(f"Aşağı yön (uçağın yerel ekseninde): ({d[0]:.2f}, {d[1]:.2f}, {d[2]:.2f})")

    base = Gf.Vec3d(0, 1, 0)
    if abs(Gf.Dot(base, d)) > 0.9:
        base = Gf.Vec3d(1, 0, 0)
    u = (base - d * Gf.Dot(base, d)).GetNormalized()
    u = Gf.Rotation(d, CAM_ROLL_DEG).TransformDir(u)

    Zc = -d                      # kameranın -Z'si = bakış yönü = aşağı
    Yc = u
    Xc = Gf.Cross(Yc, Zc)
    t = d * SENSOR_DIST          # gövdenin altına

    def _rot(X, Y, Z, tr=Gf.Vec3d(0, 0, 0)):
        mm = Gf.Matrix4d(1)
        mm.SetRow3(0, X); mm.SetRow3(1, Y); mm.SetRow3(2, Z)
        mm.SetTranslateOnly(tr)
        return mm

    # Kamera
    dcam = stage.GetPrimAtPath(UAV_PATH + "/DownCamera")
    assert dcam.IsValid(), "DownCamera yok"
    dx = UsdGeom.Xformable(dcam)
    dx.ClearXformOpOrder()
    dx.AddTransformOp().Set(_rot(Xc, Yc, Zc, t))

    # Lidar (ileri ekseni +X, aşağı bakacak)
    dlid = stage.GetPrimAtPath(UAV_PATH + "/DownLidar")
    assert dlid.IsValid(), "DownLidar yok"
    Xl, Yl, Zl = -Zc, Yc, Xc
    ql = _rot(Xl, Yl, Zl).ExtractRotationQuat()
    oa = dlid.GetAttribute("xformOp:orient")
    ta = dlid.GetAttribute("xformOp:translate")
    if oa and oa.IsValid() and ta and ta.IsValid():
        old = oa.Get()
        oa.Set(type(old)(ql.GetReal(), type(old.GetImaginary())(*ql.GetImaginary())))
        ta.Set(type(ta.Get())(t[0], t[1], t[2]))
    else:
        lx = UsdGeom.Xformable(dlid)
        lx.ClearXformOpOrder()
        lx.AddTransformOp().Set(_rot(Xl, Yl, Zl, t))

    # Doğrulama: ikisi de dünyada (0, 0, -1)'e bakmalı
    cw = UsdGeom.Xformable(dcam).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
    lw = UsdGeom.Xformable(dlid).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
    cl = (-cw.GetRow3(2)).GetNormalized()
    ll = lw.GetRow3(0).GetNormalized()
    print(f"Kamera bakış yönü: ({cl[0]:.2f}, {cl[1]:.2f}, {cl[2]:.2f})")
    print(f"Lidar ileri yönü:  ({ll[0]:.2f}, {ll[1]:.2f}, {ll[2]:.2f})")
except Exception as ex:
    print("Kamera/lidar yerleştirme hatası (uçuş devam ediyor):", ex)
# ================================================================================

# --- Veri kaydı hazırlığı (hata verirse sadece kayıt kapanır) ---
rec = {"ok": False, "saved": 0}
if RECORD:
    try:
        from PIL import Image
        cam_p, lid_p = UAV_PATH + "/DownCamera", UAV_PATH + "/DownLidar"
        assert stage.GetPrimAtPath(cam_p).IsValid(), "DownCamera yok"
        assert stage.GetPrimAtPath(lid_p).IsValid(), "DownLidar yok"
        os.makedirs(f"{OUT}/rgb", exist_ok=True)
        os.makedirs(f"{OUT}/lidar", exist_ok=True)
        rgb_ann = rep.AnnotatorRegistry.get_annotator("rgb")
        rgb_ann.attach(rep.create.render_product(cam_p, (1280, 720)))
        pc_ann = rep.AnnotatorRegistry.get_annotator("IsaacExtractRTXSensorPointCloudNoAccumulator")
        pc_ann.attach(rep.create.render_product(lid_p, [1, 1]))
        rec["ok"] = True
    except Exception as ex:
        print("Veri kaydı kapalı:", ex)

# --- Uçuş ---
uav = SingleXFormPrim(prim_path=UAV_PATH)
d0 = wp[1] - wp[0]
yaw0 = math.atan2(d0[1], d0[0])
st = {"pos": wp[0].copy(), "i": 1, "dir": d0 / np.linalg.norm(d0), "yaw": yaw0, "frame": 0}

def quat_for(yaw):
    delta = yaw - phi0
    qz = Gf.Quatd(math.cos(delta / 2), Gf.Vec3d(0, 0, math.sin(delta / 2)))
    q = qz * q0
    im = q.GetImaginary()
    return np.array([q.GetReal(), im[0], im[1], im[2]])

uav.set_world_pose(position=st["pos"], orientation=quat_for(yaw0))

def stop_flight():
    global _flight_sub
    if globals().get("_flight_sub") is not None:
        _flight_sub.unsubscribe()
        _flight_sub = None
    print("Uçuş durdu.")

def on_update(e):
    try:
        dt = e.payload["dt"]
    except Exception:
        dt = 1.0 / 60.0
    dt = min(dt, 0.1)

    # ilerle
    step = SPEED * dt
    while step > 0 and st["i"] < len(wp):
        vec = wp[st["i"]] - st["pos"]
        dist = np.linalg.norm(vec)
        if dist <= step:
            st["pos"] = wp[st["i"]].copy()
            st["i"] += 1
            step -= dist
        else:
            st["pos"] = st["pos"] + vec / dist * step
            st["dir"] = vec / dist
            step = 0

    # gidiş yönüne yumuşak dön
    tgt = math.atan2(st["dir"][1], st["dir"][0])
    diff = (tgt - st["yaw"] + math.pi) % (2 * math.pi) - math.pi
    mx = math.radians(TURN_RATE) * dt
    st["yaw"] += max(-mx, min(mx, diff))
    uav.set_world_pose(position=st["pos"], orientation=quat_for(st["yaw"]))

    # kayıt
        # kayıt
    st["frame"] += 1
    if rec["ok"] and st["frame"] % SAVE_EVERY == 0:
        try:
            rgb = rgb_ann.get_data()
            pc = pc_ann.get_data()
            if rgb is None or rgb.size == 0:
                if not rec.get("empty_warned"):
                    print("RGB verisi boş geliyor, kare atlandı")
                    rec["empty_warned"] = True
            else:
                os.makedirs(f"{OUT}/rgb", exist_ok=True)
                os.makedirs(f"{OUT}/lidar", exist_ok=True)
                i = rec["saved"]
                p_rgb = f"{OUT}/rgb/{i:05d}.png"
                Image.fromarray(rgb[:, :, :3]).save(p_rgb)
                pts_ = pc["data"] if isinstance(pc, dict) else pc
                np.save(f"{OUT}/lidar/{i:05d}.npy", pts_)
                with open(f"{OUT}/poses.txt", "a") as f:
                    f.write(f"{i:05d} {st['pos'][0]} {st['pos'][1]} {st['pos'][2]} {st['yaw']}\n")
                rec["saved"] += 1
                if rec["saved"] <= 3 or rec["saved"] % 20 == 0:
                    print(f"Kaydedildi #{rec['saved']}: {p_rgb} | diskte var mı: {os.path.exists(p_rgb)}")
        except Exception as ex:
            if not rec.get("err"):
                print("Kayıt hatası (uçuş devam ediyor):", ex)
                print("Kayıt klasörü:", os.path.abspath(OUT))
                rec["err"] = True
                print("Veri kaydı hazır ->", os.path.abspath(OUT))

    if st["i"] >= len(wp):
        stop_flight()
        print(f"Rota bitti. {rec['saved']} kare kaydedildi -> {OUT}")

omni.timeline.get_timeline_interface().play()
_flight_sub = omni.kit.app.get_app().get_update_event_stream().create_subscription_to_pop(
    on_update, name="uav_flight"
)
print("Aktif kamera:", get_active_viewport().camera_path)