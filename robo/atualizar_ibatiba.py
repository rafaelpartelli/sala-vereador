#!/usr/bin/env python3
"""Atualiza os blocos de processos do painel curado de Ibatiba (dados/ibatiba.json):
licitações, dispensas, 50 maiores contratos e totais (T), lendo a API aberta do portal E&L.
Não mexe nos demais blocos (receita, despesa, folha, atas, TCE), que seguem a data 'gerado'.
Sem dado inventado: se o portal não responder ou vier incompleto, o arquivo não é alterado."""
import json, os, re, sys, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from coletar_municipios import get, num, limpo, RAIZ, ANO

HOST = "ibatiba-es.portaltp.com.br"
ARQ = os.path.join(RAIZ, "dados", "ibatiba.json")
UG = {"PREFEITURA MUNICIPAL DE IBATIBA": "PMI", "FUNDO MUNICIPAL DA SAUDE": "FMS"}
SIT_CTR = {"VIGENTE": "V", "RESCINDIDO": "R", "TERMINO DE PRAZO": "T"}

def ug(r):
    n = limpo(r.get("unidade_gestora")).upper()
    return UG.get(n, n[:3])

def corta(s, n):
    s = limpo(s)
    return s[:n] + "…" if len(s) > n else s

def dia(s):
    s = (s or "")[:10]
    return s or None

def mes(r):
    m = re.match(r"\s*(\d+)", r.get("mes") or "")
    return int(m.group(1)) if m else 0

def transforma(lic, dis, ctr):
    L = []
    for r in lic:
        L.append([mes(r), ug(r), limpo(r.get("modalidade")), limpo(r.get("licitacao")), corta(r.get("objeto"), 119),
                  dia(r.get("abertura")), dia(r.get("homologacao")),
                  "C" if limpo(r.get("situacao")).lower().startswith("conclu") else "A",
                  round(num(r.get("valor_homologado")), 2), limpo(r.get("processo")) or None])
    L.sort(key=lambda x: (x[5] or "", x[3]), reverse=True)
    Dp = []
    for r in dis:
        bl = re.sub(r"^.*?14\.133/2021,\s*", "", limpo(r.get("base_legal")))
        Dp.append([mes(r), ug(r), limpo(r.get("dispensa")), corta(r.get("objeto"), 99), bl,
                   dia(r.get("abertura")), "C", round(num(r.get("valor_homologado", r.get("valor"))), 2)])
    Dp.sort(key=lambda x: (x[5] or "", x[2]), reverse=True)
    C = []
    for r in sorted(ctr, key=lambda r: -num(r.get("valor"))):
        doc = r.get("documento_favorecido") or ""
        nome = corta(r.get("nome_favorecido"), 39)
        if re.fullmatch(r"\d{3}\.\d{3}\.\d{3}-\d{2}", doc):  # pessoa física sem máscara: não identificar
            nome = "Pessoa física (dado protegido)"
        C.append([limpo(r.get("contrato")), dia(r.get("assinatura")), nome, limpo(r.get("categoria")),
                  corta(r.get("objeto"), 94), SIT_CTR.get(limpo(r.get("situacao")).upper(), ""),
                  round(num(r.get("valor")), 2), ug(r)])
    T = {"lic": len(lic), "licVal": round(sum(num(r.get("valor_homologado")) for r in lic), 2),
         "disp": len(dis), "dispVal": round(sum(num(r.get("valor_homologado", r.get("valor"))) for r in dis), 2),
         "ctr": len(ctr), "ctrVal": round(sum(num(r.get("valor")) for r in ctr), 2)}
    return L, Dp, C[:50], T

def main():
    D = json.load(open(ARQ, encoding="utf-8"))
    lic = get(HOST, "licitacoes", ano=ANO, mes=0, extra="False", situacao="")
    dis = get(HOST, "dispensas_inexigibilidades", ano=ANO, mes=0)
    ctr = get(HOST, "contratos", ano=ANO, mes="")
    if lic is None or dis is None or ctr is None:
        print("Portal não respondeu por completo; ibatiba.json mantido."); return 0
    ant = D.get("T", {})
    for k, n in (("lic", len(lic)), ("disp", len(dis)), ("ctr", len(ctr))):
        if ant.get(k) and n < 0.9 * ant[k]:
            print(f"Leitura suspeita ({k}: {n} contra {ant[k]}); ibatiba.json mantido."); return 0
    L, Dp, C, T = transforma(lic, dis, ctr)
    if (D.get("lic"), D.get("disp"), D.get("ctr"), D.get("T")) == (L, Dp, C, T):
        print("Sem mudanças nos processos."); return 0
    D["lic"], D["disp"], D["ctr"], D["T"] = L, Dp, C, T
    D["procGerado"] = datetime.date.today().isoformat()
    json.dump(D, open(ARQ, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"Ibatiba atualizado: {T}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
