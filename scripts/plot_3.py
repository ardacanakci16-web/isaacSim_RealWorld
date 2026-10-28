import pathlib
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

root = pathlib.Path(__file__).resolve().parent.parent
out_png = root / "plots" / "sonuc_3.png"

# En son tam uçuş kaydı ve uzun rota kaydı
cap_latest = root / "data" / "uav_capture" / "20261028_112823"
cap_long   = root / "data" / "uav_capture" / "20261021_111108"

poses_file = cap_long / "poses.txt" if (cap_long / "poses.txt").exists() else cap_latest / "poses.txt"
poses = np.loadtxt(poses_file)
# poses columns: idx, x_m, y_m, z_m, yaw_rad
x_km = poses[:, 1] / 1000.0
y_km = poses[:, 2] / 1000.0

# LiDAR nokta bulutu sayılarını gerçek .npy dosyalarından oku
lidar_dir = cap_latest / "lidar"
npy_files = sorted(lidar_dir.glob("*.npy"))
lidar_counts = []
for f in npy_files:
    arr = np.load(f, allow_pickle=True)
    lidar_counts.append(len(arr) / 1000.0)
frames = np.arange(len(lidar_counts)) * 30

# Örnek bir kare (00010) için RGB ve LiDAR 3B nokta bulutu
sample_rgb_path = cap_latest / "rgb" / "00010.png"
sample_lid_path = cap_latest / "lidar" / "00010.npy"
rgb_img = Image.open(sample_rgb_path)
lid_pts = np.load(sample_lid_path, allow_pickle=True)

fig = plt.figure(figsize=(15, 8.5), dpi=150)
fig.patch.set_facecolor("#111622")

gs = fig.add_gridspec(2, 2, width_ratios=[1.1, 1.0], height_ratios=[1.0, 1.0], hspace=0.32, wspace=0.24)

# 1) Sol Üst: Gerçek Kayıtlı ENU Uçuş Yörüngesi (poses.txt)
ax1 = fig.add_subplot(gs[0, 0])
ax1.set_facecolor("#182032")
ax1.plot(x_km, y_km, color="#29b6f6", linewidth=2.5, label=f"Kaydedilen Uçuş Rotası ({len(poses)} Poz Kaydı)")
ax1.scatter(x_km[0], y_km[0], color="#00e676", s=80, zorder=5, label="Başlangıç: SAÜ Esentepe (z=120m)")
ax1.scatter(x_km[-1], y_km[-1], color="#ffca28", s=70, zorder=5, label="Son Kayıt Noktası")
ax1.set_title("Gerçek Uçuş Kaydı ENU Yörüngesi (data/uav_capture/poses.txt)", color="white", fontsize=11, weight="bold")
ax1.set_xlabel("Doğu (ENU X) [km]", color="#cfd8dc")
ax1.set_ylabel("Kuzey (ENU Y) [km]", color="#cfd8dc")
ax1.grid(True, linestyle="--", alpha=0.25, color="#90a4ae")
ax1.tick_params(colors="#b0bec5")
ax1.legend(facecolor="#111622", edgecolor="#37474f", labelcolor="white", fontsize=8.5, loc="best")

# 2) Sağ Üst: Gerçek RTX LiDAR Nokta Bulutu Yoğunluğu
ax2 = fig.add_subplot(gs[0, 1])
ax2.set_facecolor("#182032")
ax2.plot(frames, lidar_counts, color="#00e676", marker="o", markersize=3.5, linewidth=1.8,
         label=f"Kalibre Sensör (z=-1.37m): Ortalama {np.mean(lidar_counts):.2f}k nokta/kare")
ax2.axhline(np.mean(lidar_counts), color="#69f0ae", linestyle=":", alpha=0.6)
ax2.set_title("Kare Başına Kaydedilen RTX LiDAR Nokta Sayısı (20261028_112823)", color="white", fontsize=11, weight="bold")
ax2.set_xlabel("Simülasyon Karesi (SAVE_EVERY = 30)", color="#cfd8dc")
ax2.set_ylabel("Nokta Sayısı (×10³ nokta / kare)", color="#cfd8dc")
ax2.grid(True, linestyle="--", alpha=0.25, color="#90a4ae")
ax2.tick_params(colors="#b0bec5")
ax2.legend(facecolor="#111622", edgecolor="#37474f", labelcolor="white", fontsize=8.5, loc="lower right")

# 3) Sol Alt: Alt Kamera (DownCamera) Kaydedilen RGB Görüntüsü
ax3 = fig.add_subplot(gs[1, 0])
ax3.imshow(rgb_img)
ax3.set_title("Alt Kamera (DownCamera) Kaydı: rgb/00010.png (1280×720)", color="white", fontsize=11, weight="bold")
ax3.axis("off")

# 4) Sağ Alt: Eşzamanlı RTX LiDAR 3B Nokta Bulutu Dağılımı (lidar/00010.npy)
ax4 = fig.add_subplot(gs[1, 1])
ax4.set_facecolor("#0d111a")
sc = ax4.scatter(lid_pts[:, 1], lid_pts[:, 2], c=lid_pts[:, 0], cmap="viridis", s=2.0, alpha=0.85)
cbar = plt.colorbar(sc, ax=ax4, pad=0.02)
cbar.set_label("Mesafe / Derinlik X [m]", color="#cfd8dc", fontsize=8.5)
cbar.ax.tick_params(colors="#b0bec5", labelsize=8)
ax4.set_title(f"Eşzamanlı RTX LiDAR Nokta Bulutu: lidar/00010.npy ({len(lid_pts)} nokta)", color="white", fontsize=11, weight="bold")
ax4.set_xlabel("Sensör Y Ekseni [m]", color="#cfd8dc")
ax4.set_ylabel("Sensör Z Ekseni [m]", color="#cfd8dc")
ax4.grid(True, linestyle="--", alpha=0.2, color="#90a4ae")
ax4.tick_params(colors="#b0bec5")

plt.savefig(out_png, facecolor=fig.get_facecolor(), edgecolor="none", bbox_inches="tight")
plt.close()
print("[OK] plots/sonuc_3.png gercek ucus verileriyle guncellendi.")
