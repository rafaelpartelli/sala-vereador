"""Envia e-mail quando a atualização de Ibatiba terminar com alguma fase em 'mantido' ou com erro.
Uso: python3 robo/alerta_email.py <arquivo_de_log>
Configuração fora do repositório: ~/.robo_vereador_mail (chave=valor): host, porta, usuario, senha, para.
Sem o arquivo, não envia nada (só avisa uma linha)."""
import os, re, sys, smtplib, ssl, datetime
from email.message import EmailMessage

def main():
    log = open(sys.argv[1], encoding="utf-8", errors="replace").read() if len(sys.argv) > 1 else ""
    ruins = [l.strip() for l in log.splitlines() if re.search(r"mantido|erro|falhou|Traceback|ALERTA TCE", l, re.I) and "Deprecation" not in l]
    if not ruins: return 0
    cfg = {}
    try:
        for l in open(os.path.expanduser("~/.robo_vereador_mail"), encoding="utf-8"):
            if "=" in l and not l.strip().startswith("#"):
                k, v = l.split("=", 1); cfg[k.strip()] = v.strip()
    except OSError:
        print("Alerta: %d fase(s) em 'mantido', mas ~/.robo_vereador_mail não existe; e-mail não enviado." % len(ruins)); return 0
    m = EmailMessage()
    m["Subject"] = "Painel de Ibatiba: %d aviso(s) do robô em %s" % (len(ruins), datetime.date.today().strftime("%d/%m/%Y"))
    m["From"] = cfg["usuario"]; m["To"] = cfg.get("para", cfg["usuario"])
    m.set_content("O robô do painel de Ibatiba terminou com avisos. Linhas com 'mantido' indicam fases em que o painel publicado não foi alterado; linhas 'ALERTA TCE' indicam limite cruzado.\n\n" + "\n".join(ruins) +
                  "\n\nSaída completa:\n" + log[-4000:])
    try:
        with smtplib.SMTP_SSL(cfg.get("host", "smtp.hostinger.com"), int(cfg.get("porta", 465)), context=ssl.create_default_context(), timeout=60) as s:
            s.login(cfg["usuario"], cfg["senha"]); s.send_message(m)
        print("Alerta enviado para %s." % m["To"])
    except Exception as e:
        print("Alerta: falha ao enviar e-mail (%s)." % e)
    return 0

if __name__ == "__main__":
    sys.exit(main())
