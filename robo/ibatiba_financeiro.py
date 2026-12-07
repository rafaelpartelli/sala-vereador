"""Blocos financeiros e atas do painel curado de Ibatiba (fases 1 e 2).
Fase 1: dados/ibatiba.json (mensal, funcao, topFav, origem) e dados/funcao.json.
Fase 2: dados/atas.json (totais, meses, maiores fornecedores e processos).
Tudo vem da API aberta do portal. Se algo falhar ou não fechar as contas, nada é gravado."""
import re, json, unicodedata, datetime, concurrent.futures as cf
from coletar_municipios import get, num, limpo, sem_codigo, ANO

def corta(s, n):
    s = limpo(s)
    return s[:n] + "…" if len(s) > n else s

def semac(s):
    s = unicodedata.normalize("NFD", s or "")
    return "".join(c for c in s if unicodedata.category(c) != "Mn")

def chave(s):  # une variantes de grafia do mesmo rótulo (70 / 70%, espaços soltos)
    return re.sub(r"[\s%]", "", semac(s).upper())

def ug_curto(r):
    return "FMS" if "FUNDO" in limpo(r.get("unidade_gestora")).upper() else "PMI"

def eh_pf(r):
    doc = r.get("documento_favorecido") or ""
    nome = limpo(r.get("nome_favorecido")).upper()
    return ("*" in doc) or bool(re.fullmatch(r"\d{3}\.\d{3}\.\d{3}-\d{2}", doc)) or nome.startswith("PESSOAL")

def r2(x): return round(x + 0.0, 2)

def agrega(rows, campo, valor="valor", n=None, nome=sem_codigo):
    """Soma por rótulo, unindo variantes de grafia; devolve [[rotulo, valor], ...] em ordem decrescente."""
    acc = {}
    for r in rows:
        rot = nome(r.get(campo)) or "Sem informação"
        k = chave(rot); a = acc.setdefault(k, {"v": 0.0, "rot": {}})
        v = num(r.get(valor)); a["v"] += v; a["rot"][rot] = a["rot"].get(rot, 0) + v
    out = [[max(a["rot"].items(), key=lambda kv: kv[1])[0], r2(a["v"])] for a in acc.values()]
    out.sort(key=lambda kv: -kv[1])
    return out[:n] if n else out

def baixa(host):
    """Lê os 12 meses de liquidações, empenhos, pagamentos e receitas. None se algo falhar."""
    def um(args):
        metodo, m = args
        return (metodo, m), get(host, metodo, ano=ANO, mes=m)
    jobs = [(mt, m) for m in range(1, 13) for mt in ("liquidacoes", "empenhos", "pagamentos", "execucao_receitas")]
    res = {}
    with cf.ThreadPoolExecutor(4) as ex:
        for k, v in ex.map(um, jobs): res[k] = v
    return res

def fase1(host, D, FJ_old, hoje):
    """Devolve (D_atualizado, funcao_json) ou None (com aviso) se não passar nas verificações."""
    res = baixa(host)
    um = 0
    for m in range(1, 13):
        R = res[("execucao_receitas", m)]
        if R is None: print("Fase 1: receita do mês %d não respondeu; mantido." % m); return None
        if R: um = m
    if um < 1: print("Fase 1: sem receita; mantido."); return None
    for m in range(1, um + 1):
        for mt in ("liquidacoes", "empenhos", "pagamentos", "execucao_receitas"):
            if not res[(mt, m)]: print("Fase 1: %s do mês %d vazio ou sem resposta; mantido." % (mt, m)); return None
    soma = lambda mt, m, c="valor": sum(num(r.get(c)) for r in res[(mt, m)])
    mensal = [[m, r2(soma("execucao_receitas", m, "valor_realizado")), r2(soma("empenhos", m)),
               r2(soma("liquidacoes", m)), r2(soma("pagamentos", m))] for m in range(1, um + 1)]
    # trava: meses 1 a 3 precisam bater com o painel atual (mesmas definições de série)
    for novo, ant in zip(mensal[:3], D.get("mensal", [])[:3]):
        for i in (1, 2, 3, 4):
            if ant[i] and abs(novo[i] - ant[i]) / ant[i] > 0.001:
                print("Fase 1: série mudou (mês %d, coluna %d: %s contra %s); mantido." % (novo[0], i, novo[i], ant[i])); return None
    liq = [r for m in range(1, um + 1) for r in res[("liquidacoes", m)]]
    # funções, favorecidos, origem
    fun = agrega(liq, "funcao")
    top_fav = []
    acc = {}
    for r in liq:
        if eh_pf(r): continue
        n = limpo(r.get("nome_favorecido")) or "Sem nome"; acc[n] = acc.get(n, 0) + num(r.get("valor"))
    top_fav = [[corta(k, 46), r2(v)] for k, v in sorted(acc.items(), key=lambda kv: -kv[1])[:10]]
    org = {}
    for m in range(1, um + 1):
        for r in res[("execucao_receitas", m)]:
            k = limpo(r.get("conta_origem")) or "Sem origem"; org[k] = org.get(k, 0) + num(r.get("valor_realizado"))
    nomes_ant = [x[0] for x in D.get("origem", [])]
    origem = [[n, r2(org.get(n, 0))] for n in nomes_ant]
    origem += [[n, r2(v)] for n, v in sorted(org.items(), key=lambda kv: -kv[1]) if n not in nomes_ant and v]
    # funcao.json
    funcoes = []
    for nome, tot in fun:
        rows = [r for r in liq if (sem_codigo(r.get("funcao")) or "Sem informação") == nome]
        favs = {}; pf = [0.0, 0]
        for r in rows:
            if eh_pf(r): pf[0] += num(r.get("valor")); pf[1] += 1; continue
            n = limpo(r.get("nome_favorecido")) or "Sem nome"; favs[n] = favs.get(n, 0) + num(r.get("valor"))
        ugs = {}
        for r in rows: ugs[ug_curto(r)] = ugs.get(ug_curto(r), 0) + num(r.get("valor"))
        funcoes.append({"n": nome, "t": tot, "q": len(rows),
            "m": [r2(sum(num(r.get("valor")) for r in res[("liquidacoes", m)] if (sem_codigo(r.get("funcao")) or "Sem informação") == nome)) for m in range(1, um + 1)],
            "sub": agrega(rows, "subfuncao"), "grp": agrega(rows, "grupo_despesa"),
            "el": agrega(rows, "elemento_despesa", n=10), "pr": agrega(rows, "programa"), "fo": agrega(rows, "fonte_recurso"),
            "ug": [[k, r2(v)] for k, v in sorted(ugs.items(), key=lambda kv: -kv[1])],
            "fav": [[k, r2(v)] for k, v in sorted(favs.items(), key=lambda kv: -kv[1])[:10]], "pf": [r2(pf[0]), pf[1]]})
    # trava: as contas fecham
    tl = sum(x[3] for x in mensal)
    if abs(sum(f["t"] for f in funcoes) - tl) > 1 or abs(sum(f[1] for f in fun) - tl) > 1:
        print("Fase 1: soma das funções não fecha com a liquidação mensal; mantido."); return None
    for i in range(um):
        if abs(sum(f["m"][i] for f in funcoes) - mensal[i][3]) > 1:
            print("Fase 1: mês %d não fecha entre funções e série mensal; mantido." % (i + 1)); return None
    for f in funcoes:
        for k in ("sub", "grp", "pr", "fo"):
            if abs(sum(x[1] for x in f[k]) - f["t"]) > 1: print("Fase 1: %s de %s não fecha; mantido." % (k, f["n"])); return None
    D2 = dict(D)
    D2["mensal"] = mensal; D2["funcao"] = fun[:len(D.get("funcao", [])) or 8]; D2["topFav"] = top_fav; D2["origem"] = origem
    D2["finGerado"] = hoje.isoformat(); D2["gerado"] = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    FJ = {"gerado": hoje.isoformat(), "fonte": "Portal da Transparência de Ibatiba, liquidações %d (até %s)" % (ANO, hoje.strftime("%d/%m/%Y")),
          "funcoes": funcoes}
    print("Fase 1 ok: receita %.2f, liquidado %.2f, até o mês %d." % (sum(x[1] for x in mensal), tl, um))
    return D2, FJ

# ---------------------------------------------------------------- Fase 2: atas
def sit_ata(s):
    s = semac(limpo(s)).upper()
    if s.startswith("VIGENTE"): return "V"
    if s.startswith("TERMINO"): return "T"
    if s.startswith("RESCIND"): return "R"
    if s.startswith("CANCEL"): return "X"
    return "?"

def fase2(host, A_old, hoje):
    ata = get(host, "atas", ano=ANO, mes="")
    if not ata: print("Fase 2: atas não responderam; mantido."); return None
    if A_old.get("T", {}).get("atas") and len(ata) < 0.9 * A_old["T"]["atas"]:
        print("Fase 2: leitura suspeita (%d atas contra %d); mantido." % (len(ata), A_old["T"]["atas"])); return None
    rot = {}  # rótulo já restaurado (acentos) por nome normalizado
    for g in A_old.get("grupos", []): rot[chave(g[6])] = g[6]
    for t in A_old.get("top", []): rot[chave(t[0])] = t[0]
    nome = lambda n: rot.get(chave(n), limpo(n))
    velho = {g[0]: g for g in A_old.get("grupos", [])}
    forn = {}; mes = {}; proc = {}
    T = {"atas": len(ata), "valor": 0, "vig": 0, "term": 0, "resc": 0, "canc": 0, "big": 0, "big6": 0, "fms": [0, 0.0], "pmi": [0, 0.0]}
    for r in ata:
        v = num(r.get("valor")); s = sit_ata(r.get("situacao")); n = limpo(r.get("nome_favorecido")) or "Sem nome"
        T["valor"] += v
        T[{"V": "vig", "T": "term", "R": "resc", "X": "canc"}.get(s, "vig")] += 1
        if v > 500000: T["big"] += 1
        if v > 6000000: T["big6"] += 1
        u = "fms" if "FUNDO" in limpo(r.get("unidade_gestora")).upper() else "pmi"
        T[u][0] += 1; T[u][1] += v
        a = forn.setdefault(chave(n), [n, 0.0, 0]); a[1] += v; a[2] += 1
        m = (r.get("assinatura") or "")[5:7]
        if m: x = mes.setdefault(m, [0, 0.0]); x[0] += 1; x[1] += v
        proc.setdefault(limpo(r.get("processo")), []).append(r)
    if T["vig"] + T["term"] + T["resc"] + T["canc"] != T["atas"] or "?" in {sit_ata(r.get("situacao")) for r in ata}:
        print("Fase 2: situação de ata desconhecida; mantido."); return None
    pr = [r for r in ata if re.search(r"PERP", r.get("objeto") or "", re.I)]  # Programa Estadual de Registro de Preços
    T["perp"] = [len(pr), round(sum(num(r.get("valor")) for r in pr)), len({limpo(r.get("nome_favorecido")) for r in pr}), len({limpo(r.get("processo")) for r in pr})]
    ordf = sorted(forn.values(), key=lambda x: -x[1])
    T.update({"valor": round(T["valor"]), "processos": len(proc), "fornecedores": len(forn),
              "top5": round(sum(x[1] for x in ordf[:5])), "top10": round(sum(x[1] for x in ordf[:10])),
              "fms": [T["fms"][0], round(T["fms"][1])], "pmi": [T["pmi"][0], round(T["pmi"][1])],
              "minTotal": A_old.get("T", {}).get("minTotal", 100000)})
    grupos = []
    for p, rs in proc.items():
        tot = sum(num(r.get("valor")) for r in rs)
        if tot < T["minTotal"]: continue
        fv = {}
        for r in rs:
            n = limpo(r.get("nome_favorecido")) or "Sem nome"; fv[n] = fv.get(n, 0) + num(r.get("valor"))
        mf = max(fv.items(), key=lambda kv: kv[1])
        oc = {k: sum(1 for r in rs if sit_ata(r.get("situacao")) == k) for k in "RTX"}
        grande = max(rs, key=lambda r: num(r.get("valor")))
        ant = velho.get(p)
        grupos.append([p, min((r.get("assinatura") or "")[:10] for r in rs),
                       "S" if "FUNDO" in limpo(grande.get("unidade_gestora")).upper() else "P",
                       len(rs), round(tot), len(fv), nome(mf[0]), round(mf[1]),
                       "".join("%s%d" % (k, c) for k, c in oc.items() if c),
                       ant[9] if ant else corta(grande.get("objeto"), 110), ant[10] if ant else ""])
    grupos.sort(key=lambda g: -g[4])
    T["grupos"] = len(grupos)
    if not grupos or abs(sum(x[1] for x in mes.values()) - sum(num(r.get("valor")) for r in ata)) > 1:
        print("Fase 2: contas das atas não fecham; mantido."); return None
    A = dict(A_old)
    A.update({"gerado": hoje.isoformat(), "T": T, "grupos": grupos,
              "mes": {k: [v[0], round(v[1])] for k, v in sorted(mes.items())},
              "top": [[nome(x[0]), round(x[1]), x[2]] for x in ordf[:10]]})
    A.setdefault("curadoEm", A_old.get("gerado"))  # adesões e contratos que citam ata seguem a leitura manual anterior
    print("Fase 2 ok: %d atas, R$ %.2f, %d processos." % (T["atas"], T["valor"], T["processos"]))
    return A
