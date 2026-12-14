import os, sys
import omni.usd, omni.kit.async_engine
from pxr import Usd

# Kullanım: isaac-sim.sh --exec "open_stage_with_token.py <sahne.usd>"
# Cesium ion token'ı CESIUM_ION_TOKEN ortam değişkeninden okunur ve sadece
# session layer'a yazılır; sahne kaydedilse bile .usd dosyasına girmez.
SERVER_PATH = "/CesiumServers/IonOfficial"
TOKEN_ATTR  = "cesium:projectDefaultIonAccessToken"


async def main(path):
    ctx = omni.usd.get_context()
    ok, err = await ctx.open_stage_async(path)
    if not ok:
        print("Sahne açılamadı:", err)
        return

    token = os.environ.get("CESIUM_ION_TOKEN", "").strip()
    if not token:
        print("UYARI: CESIUM_ION_TOKEN tanımlı değil, Cesium haritası yüklenmeyecek")
        return

    stage = ctx.get_stage()
    server = stage.GetPrimAtPath(SERVER_PATH)
    if not server.IsValid():
        print(f"UYARI: {SERVER_PATH} bulunamadı, token ayarlanmadı")
        return
    with Usd.EditContext(stage, stage.GetSessionLayer()):
        server.GetAttribute(TOKEN_ATTR).Set(token)
    print("Cesium ion token'ı ortam değişkeninden yüklendi")


omni.kit.async_engine.run_coroutine(main(sys.argv[1]))
