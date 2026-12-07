"""Fase 4: bloco TCE de Ibatiba (dados/ibatiba.json['tce']) e mapa dos 78 municípios (dados/mapa.json)
lidos da API pública do Painel de Controle do TCE-ES. Se algo falhar ou não fechar, nada é gravado (devolve None)."""
import json, re, time, urllib.request, concurrent.futures as cf
from coletar_municipios import UA, ANO

HOST = "https://paineldecontrole.tcees.tc.br"
IBGE = 3202454
MESES = ["", "janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]

def api(caminho):
    for t in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(HOST + caminho, headers=UA), timeout=60) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception:
            if t == 2: return None
            time.sleep(2 * (t + 1))

def esferas():
    S = api("/api/Settings/GetAll")
    if S is None: return None
    achados = {}
    def anda(o):
        if isinstance(o, dict):
            if {"codigoIBGE", "idEsferaAdministrativa", "nomeEsferaAdministrativa"} <= set(o):
                if str(o["codigoIBGE"]).startswith("32") and len(str(o["codigoIBGE"])) == 7:
                    achados[int(o["codigoIBGE"])] = (int(o["idEsferaAdministrativa"]), o["nomeEsferaAdministrativa"])
            for v in o.values(): anda(v)
        elif isinstance(o, list):
            for v in o: anda(v)
    anda(S)
    return achados

def num(x):
    try: return float(str(x).replace(",", "."))
    except Exception: return None

def indicadores(i):
    a = ANO
    c = {"s": "/api/MunicipioControllers/Saude/GetSumario?anoExercicio=%d&idEsferaAdministrativa=%d" % (a, i),
         "e": "/api/MunicipioControllers/Educacao/GetSumario?anoExercicio=%d&idEsferaAdministrativa=%d" % (a, i),
         "p": "/api/MunicipioControllers/PessoalExecutivo/GetSumario?idEsferaAdministrativa=%d&anoExercicio=%d" % (i, a),
         "d": "/api/MunicipioControllers/LimiteDespesaReceita/GetLimiteDespesaReceita?anoExercicio=%d&idEsferaAdministrativa=%d" % (a, i)}
    return {k: api(v) for k, v in c.items()}

def r2(x): return None if x is None else round(float(x), 2)

def tce(D_old, mapa_old, hoje):
    """Devolve (tce_dict, mapa_dict) ou None."""
    E = esferas()
    if not E or IBGE not in E or len(E) != 78:
        print("Fase 4: lista de municípios do TCE incompleta (%s); mantido." % (len(E) if E else "sem resposta")); return None
    with cf.ThreadPoolExecutor(6) as ex:
        res = dict(zip(E, ex.map(lambda k: indicadores(E[k][0]), E)))
    nomes = {r[0]: r[1] for r in mapa_old.get("rows", [])}
    rows = []
    for ibge in sorted(E):
        x = res[ibge]
        if any(v is None for v in x.values()):
            print("Fase 4: %s sem resposta completa; mantido." % E[ibge][1]); return None
        v = [r2(x["s"].get("aplicacaoPercentual")), r2(x["e"].get("aplicacaoPercentual")), r2(x["p"].get("valorPercentual")), num(x["d"].get("valorApurado"))]
        if any(t is None or not (0 <= t <= 300) for t in v):
            print("Fase 4: valor fora do intervalo em %s %s; mantido." % (E[ibge][1], v)); return None
        rows.append([ibge, nomes.get(ibge, E[ibge][1])] + [r2(t) for t in v])
    # mês de referência: o da dívida consolidada de Ibatiba (o painel mostra o mesmo mês nos indicadores)
    iid = E[IBGE][0]
    dv = api("/api/MunicipioControllers/Endividamento/GetDividaConsolidadaLiquidaAnual?idEsferaAdministrativa=%d&anoExercicio=%d" % (iid, ANO))
    rx = api("/api/MunicipioControllers/ReceitaDespesa/GetReceitaXDespesaResumoPorEsferaAdministrativaBarrasHorizontais?idEsferaAdministrativa=%d&anoExercicio=%d" % (iid, ANO))
    pc = api("/api/MunicipioControllers/PessoalConsolidado/GetSumario?idEsferaAdministrativa=%d&anoExercicio=%d" % (iid, ANO))
    pl = api("/api/MunicipioControllers/PessoalLegislativo/GetSumario?idEsferaAdministrativa=%d&anoExercicio=%d" % (iid, ANO))
    if not (dv and rx and pc and pl and dv.get("mes")):
        print("Fase 4: blocos de Ibatiba incompletos; mantido."); return None
    mes = int(dv["mes"])
    ref = "Painel de Controle TCE-ES, acumulado até %s/%d" % (MESES[mes], ANO)
    x = res[IBGE]; s, e, p, d = x["s"], x["e"], x["p"], x["d"]
    bar = {b["nome"]: b["valor"] for b in rx}
    t_old = D_old.get("tce", {})
    T = {"saude": {"aplicado": s["aplicacao"], "pct": r2(s["aplicacaoPercentual"]), "percapita": r2(s["aplicacaoPerCapita"]), "rank": s["rankingMunicipal"], "min": 15},
         "edu": {"aplicado": e["aplicacao"], "pct": r2(e["aplicacaoPercentual"]), "percapita": r2(e["aplicacaoPerCapita"]), "rank": e["rankingMunicipal"], "min": 25,
                 "fundebMag": r2(e["aplicacaoPercentualMagisterio"]), "fundeb": e["receitaArrecadadaFUNDEB"], "minMag": 70},
         "pessoalCons": {"valor": pc["valor"], "pct": r2(pc["valorPercentual"]), "rcl": pc["valorRCL"], "rank": pc["rankingMunicipal"], "lim": 60},
         "pessoalExec": {"valor": p["valor"], "pct": r2(p["valorPercentual"]), "rank": p["rankingMunicipal"], "lim": 54,
                         "alerta": t_old.get("pessoalExec", {}).get("alerta", 48.6), "prud": t_old.get("pessoalExec", {}).get("prud", 51.3)},
         "pessoalLeg": {"valor": pl["valor"], "pct": r2(pl["valorPercentual"]), "lim": 6},
         "despReceita": {"apurado": num(d["valorApurado"]), "alerta": d["valorAlerta"], "max": d["valorMaximo"]},
         "rxd": {"recPrev": bar["Receita prevista"], "recArrec": bar["Receita arrecadada"], "despPrev": bar["Despesa prevista"], "despLiq": bar["Despesa liquidada"]},
         "ref": ref}
    # travas
    if t_old.get("ref"):
        m = re.search(r"até (\w+)/(\d{4})", t_old["ref"])
        if m and m.group(2) == str(ANO) and m.group(1) in MESES and MESES.index(m.group(1)) > mes:
            print("Fase 4: mês de referência recuou (%s para %s); mantido." % (m.group(1), MESES[mes])); return None
    if T["saude"]["rank"] is None or not (1 <= T["saude"]["rank"] <= 78) or not (1 <= T["edu"]["rank"] <= 78):
        print("Fase 4: ranking inválido; mantido."); return None
    if T["rxd"]["recArrec"] <= 0 or T["rxd"]["despLiq"] <= 0:
        print("Fase 4: receita ou despesa zeradas; mantido."); return None
    mapa = {"cols": mapa_old.get("cols", ["ibge", "municipio", "saude", "educacao", "pessoalExec", "despReceita"]), "rows": rows, "ref": ref}
    print("Fase 4 ok: TCE-ES até %s/%d, 78 municípios, Ibatiba: saúde %.2f%%, educação %.2f%%, pessoal Executivo %.2f%%." % (MESES[mes], ANO, T["saude"]["pct"], T["edu"]["pct"], T["pessoalExec"]["pct"]))
    return T, mapa
