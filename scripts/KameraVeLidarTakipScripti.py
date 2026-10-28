import omni.usd
import omni.replicator.core as rep

UAV_PATH = "/World/sabit_kanat_iha"
stage = omni.usd.get_context().get_stage()

# --- 1) Aşağı bakan kamera için ikinci pencere ---
cam_path = UAV_PATH + "/DownCamera"
try:
    from omni.kit.viewport.utility import create_viewport_window
    win = create_viewport_window("Alt Kamera", width=640, height=360)
    win.viewport_api.camera_path = cam_path
    print("Alt Kamera penceresi açıldı")
except Exception as ex:
    print("İkinci pencere scriptle açılamadı:", ex)
    print("Elle aç: Window -> Viewport -> Viewport 2, sol üstten kamerayı DownCamera seç")

# --- 2) Lidar nokta bulutunu sahnede çiz ---
lidar_path = UAV_PATH + "/DownLidar"
rp = rep.create.render_product(lidar_path, [1, 1])
for name in ("RtxLidarDebugDrawPointCloud", "RtxLidarDebugDrawPointCloudBuffer"):
    try:
        w = rep.writers.get(name)
        w.attach([rp])
        print("Lidar çizimi açıldı:", name)
        break
    except Exception as ex:
        print(name, "olmadı:", ex)