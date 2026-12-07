"""Fase 5: adesões a atas (lista 'Íntegra das Atas de Adesão' do portal) e contratos que citam ata (objeto do contrato).
Substitui a revisão manual de atas.json. Se algo falhar ou encolher, devolve None e o arquivo atual é mantido."""
import re, html, urllib.request, datetime
from coletar_municipios import get, num, limpo, UA, ANO
from ibatiba_financeiro import corta

URL = "https://%s/consultas/documentos.aspx?id=77"

def linhas(h):
    out = []
    for tr in re.findall(r"<tr[^>]*>([\s\S]*?)</tr>", h):
        c = [limpo(html.unescape(re.sub(r"<[^>]+>", " ", x))) for x in re.findall(r"<t[dh][^>]*>([\s\S]*?)</t[dh]>", tr)]
        if len(c) >= 5: out.append(c)
    return out

def parse_adesoes(h):
    out = []
    for c in linhas(h):
        m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", c[1])
        if not m or int(m.group(3)) != ANO: continue
        d = c[4]
        n = re.search(r"Contrato\s*n[°ºo.]?\s*(\d+)\s*[/-]\s*(\d{4})", d, re.I)
        if not n or not re.search(r"Ades[aã]o", d, re.I): continue
        at = re.search(r"Ata de Registro de Pre[cç]os\s*n[°ºo.]?\s*(\d+)\s*[/-]\s*(\d{4})", d, re.I)
        emp = re.search(r"Empresa:\s*(.+?)\s*(?:[;,\-–]\s*)?CNPJ", d, re.I)
        val = re.search(r"Valor:\s*(?:R\$\s*)?([\d.]+,\d{2})", d, re.I)
        obj = re.search(r"Objeto:\s*(.+)$", d, re.I)
        if not (at and emp and val): continue
        out.append(["%s-%s-%s" % (m.group(3), m.group(2), m.group(1)), "%03d/%s" % (int(n.group(1)), n.group(2)),
                    "%03d/%s" % (int(at.group(1)), at.group(2)), limpo(emp.group(1)),
                    float(val.group(1).replace(".", "").replace(",", ".")),
                    corta((obj.group(1) if obj else "").rstrip(". "), 90)])
    return out

def aplica(host, A, hoje):
    try:
        with urllib.request.urlopen(urllib.request.Request(URL % host, headers=UA), timeout=120) as r:
            h = r.read().decode("utf-8", "replace")
    except Exception as e:
        print("Fase 5: lista de adesões não respondeu (%s); mantido." % e); return None
    ad = parse_adesoes(h)
    ant = {a[1] for a in A.get("adesoes", [])}
    if not ad or not ant <= {a[1] for a in ad}:
        print("Fase 5: leitura das adesões suspeita (%d lidas, %d conhecidas); mantido." % (len(ad), len(ant))); return None
    ctr = get(host, "contratos", ano=ANO, mes="")
    if not ctr or len(ctr) < 0.9 * len(A.get("ctrAta", [])) :
        print("Fase 5: contratos não responderam; mantido."); return None
    nums = {a[1] for a in ad}
    ca = []
    for r in ctr:
        k = limpo(r.get("contrato"))
        if re.sub(r"^0+", "", k.split("/")[0]).zfill(3) + "/" + k.split("/")[-1] in nums: continue
        if re.search(r"\bata\b|integrantes do cons[oó]rcio", limpo(r.get("objeto")), re.I):
            o = limpo(html.unescape(r.get("objeto")))
            ca.append([k, limpo(html.unescape(r.get("nome_favorecido"))), round(num(r.get("valor")), 2), corta(o, 100)])
    ca.sort(key=lambda x: x[0])
    B = dict(A)
    B["adesoes"], B["ctrAta"] = ad, ca
    B["curadoEm"] = None
    B["adesoesLido"] = hoje.isoformat()
    print("Fase 5 ok: %d adesões em %d, %d contratos que citam ata." % (len(ad), ANO, len(ca)))
    return B
