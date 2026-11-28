import os, time, pjsua2 as pj
from jarvis.core import config  # laedt .env
ep = pj.Endpoint(); ep.libCreate(); c = pj.EpConfig(); c.logConfig.level = 4; c.uaConfig.threadCnt = 0; c.uaConfig.mainThreadOnly = True; c.uaConfig.userAgent = "Jarvis"; ep.libInit(c)
ep.audDevManager().setNullDev()
t = pj.TransportConfig(); t.port = 5090; tid = ep.transportCreate(pj.PJSIP_TRANSPORT_UDP, t); ep.libStart()
class A(pj.Account):
    def onRegState(self, p):
        i = self.getInfo(); print("REG", i.regStatus, i.regStatusText, "aktiv" if i.regIsActive else "inaktiv", flush=True)
ac = pj.AccountConfig(); ac.idUri = "sip:jarvis@fritz.box"; ac.regConfig.registrarUri = "sip:fritz.box:5060"; ac.regConfig.timeoutSec = 300; ac.sipConfig.transportId = tid
ac.sipConfig.authCreds.append(pj.AuthCredInfo("digest", "*", "jarvis", 0, os.environ["FRITZ_SIP_PASSWORD"]))
a = A(); a.create(ac); [ep.libHandleEvents(100) for _ in range(80)]; i = a.getInfo(); print("ENDE", i.regStatus, i.regStatusText); a.shutdown(); ep.libDestroy()
