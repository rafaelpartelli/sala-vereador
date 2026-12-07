"""Fase 3: dados/painel.json (elementos, folha, subvenções, obras, investimento, custeio, transferências,
serviços contínuos) lido da API aberta do portal, com os nomes como o portal os traz.
Se algo falhar ou não fechar as contas, nada é gravado (a função devolve None)."""
import re, html
from coletar_municipios import get, num, limpo, sem_codigo, ANO
from ibatiba_financeiro import chave, eh_pf, corta, semac, baixa

VK = ["E", "C", "M", "P", "G", "O"]
VINC = {"ESTATUTARIO": "E", "ESTABILITARIO": "E", "CONTRATADO": "C", "COMISSIONADO": "M",
        "AGENTE POLITICO": "P", "ELEITO": "P", "ESTAGIARIO": "G"}  # demais (cedido, inativo, pensionista): "O"

SIGLAS = {"PEB", "AI", "AF", "ASG", "ASGE", "TNSS", "AGSAE", "ASAE", "PACS", "CIM", "UBS", "CRAS", "CREAS", "SUS", "ME", "EPP",
          "APAE", "CAMAG", "IVG", "WH", "EMEF", "EMEI", "ESF", "II", "III", "IV", "VI", "VII", "SA", "CMEI", "CAPS", "NASF", "PSF"}
PEQ = {"de", "da", "do", "das", "dos", "e", "em", "para", "com", "no", "na", "nos", "nas", "a", "o", "ao", "à", "por"}

def _palavras(s, titulo):
    s = limpo(html.unescape(s or ""))
    if not s or s != s.upper(): return s  # já tem caixa mista: mantém como veio
    out = []
    for i, w in enumerate(s.split(" ")):
        b = re.sub(r"[^A-Za-z]", "", semac(w))
        if b in SIGLAS: out.append(w)
        elif w.lower() in PEQ and i: out.append(w.lower())
        elif titulo or i == 0: out.append(w[:1] + w[1:].lower())
        else: out.append(w.lower())
    return " ".join(out)

def titulo(s): return _palavras(s, True)    # nomes próprios (favorecidos)
def sentenca(s): return _palavras(s, False)  # cargos e secretarias

def ri(x): return int(round(x))
def val(r): return num(r.get("valor"))
def vinculo(r): return VINC.get(semac(limpo(r.get("regime"))).upper(), "O")
def el(r): return sem_codigo(r.get("elemento_despesa")) or "Sem informação"
def gr(r): return sem_codigo(r.get("grupo_despesa")) or "Sem informação"

def top_nome(rows, n=10, ignora_pf=True):
    acc = {}
    for r in rows:
        if ignora_pf and eh_pf(r): continue
        k = titulo(html.unescape(limpo(r.get("nome_favorecido")))) or "Sem nome"; k = re.sub(r"\s*&\s*", " & ", k)
        a = acc.setdefault(chave(k), [k, 0.0, 0]); a[1] += val(r); a[2] += 1
    return [[a[0], ri(a[1]), a[2]] for a in sorted(acc.values(), key=lambda a: -a[1])[:n]]

def top_rot(rows, fn, n=10):
    acc = {}
    for r in rows:
        k = fn(r); a = acc.setdefault(chave(k), [k, 0.0, 0]); a[1] += val(r); a[2] += 1
    return [[a[0], ri(a[1]), a[2]] for a in sorted(acc.values(), key=lambda a: -a[1])[:n]]

def serie(rows, um):
    m = [0.0] * um
    for r in rows: m[r["__m"] - 1] += val(r)
    return [ri(x) for x in m]

def secretaria(r):
    s = sem_codigo(r.get("secretaria")) or "Sem lotação"
    return sentenca(re.sub(r"^SEC\.? ?MUN\.? (DE|DA|DO)\s+", "", s, flags=re.I).strip())

def folha(S):
    mes = {k: [0, 0.0] for k in VK}; cargos = {k: {} for k in VK}; sec = {}
    for r in S:
        k = vinculo(r); b = num(r.get("valor_rem07"))
        mes[k][0] += 1; mes[k][1] += b
        c = cargos[k].setdefault(sentenca(r.get("cargo")) or "Sem cargo", [0, 0.0]); c[0] += 1; c[1] += b
        s = sec.setdefault(secretaria(r), {"n": 0, "f": 0.0, "v": {}}); s["n"] += 1; s["f"] += b
        v = s["v"].setdefault(k, [0, 0.0]); v[0] += 1; v[1] += b
    return mes, cargos, sec

def painel(host, D, P_old, hoje):
    res = baixa(host)
    um = 0
    for m in range(1, 13):
        R = res[("execucao_receitas", m)]
        if R is None: print("Fase 3: receita do mês %d não respondeu; mantido." % m); return None
        if R: um = m
    if um < 1: print("Fase 3: sem receita; mantido."); return None
    liq, pag, rec = [], [], []
    for m in range(1, um + 1):
        L, Pg, R = res[("liquidacoes", m)], res[("pagamentos", m)], res[("execucao_receitas", m)]
        if not L or not Pg: print("Fase 3: liquidações ou pagamentos do mês %d vazios; mantido." % m); return None
        liq += [dict(r, __m=m) for r in L]; pag += [dict(r, __m=m) for r in Pg]; rec += [dict(r, __m=m) for r in R]
    # elementos por mês (rótulo do portal, variantes unidas)
    acc = {}
    for r in liq:
        a = acc.setdefault(chave(el(r)), {"rot": {}, "m": [0.0] * um}); a["m"][r["__m"] - 1] += val(r)
        a["rot"][el(r)] = a["rot"].get(el(r), 0) + val(r)
    rows = [[max(a["rot"].items(), key=lambda kv: kv[1])[0], ri(sum(a["m"])), [ri(x) for x in a["m"]]] for a in acc.values()]
    rows.sort(key=lambda x: -x[1])
    gm = lambda rx: serie([r for r in liq if re.search(rx, gr(r), re.I)], um)
    grupos = {"cor": gm("OUTRAS DESPESAS CORRENTES"), "pes": gm("PESSOAL"), "inv": gm("INVESTIMENTOS"), "amo": gm("AMORTIZ")}
    totMes = serie(liq, um)
    inv = [r for r in liq if re.search("INVESTIMENTOS", gr(r), re.I)]
    cus = [r for r in liq if re.search("OUTRAS DESPESAS CORRENTES", gr(r), re.I)]
    invB = {"tot": sum(grupos["inv"]), "mes": grupos["inv"], "elem": top_rot(inv, el), "fav": top_nome(inv)}
    cusB = {"tot": sum(grupos["cor"]), "mes": grupos["cor"], "elem": top_rot(cus, el), "fav": top_nome(cus)}
    ob = [r for r in liq if re.match(r"(OBRAS EM ANDAMENTO|OUTRAS OBRAS E INSTALACOES)", semac(el(r)), re.I)]
    obras = {"tot": ri(sum(val(r) for r in ob)), "top": top_nome(ob, n=12, ignora_pf=False),
             "mes": {str(m): v for m, v in enumerate(serie(ob, um), 1)}}
    sb = [r for r in pag if re.match(r"OUTRAS SUBVENCOES SOCIAIS", semac(el(r)), re.I)]
    sub = {"tot": ri(sum(val(r) for r in sb)), "n": len(sb), "top": top_nome(sb, n=10, ignora_pf=False),
           "mes": {str(m): v for m, v in enumerate(serie(sb, um), 1)}}
    cap = 0.0; tr = {}
    for r in rec:
        v = num(r.get("valor_realizado")) or num(r.get("valor")); o = semac(limpo(r.get("conta_origem")))
        if re.match(r"Transferencias", o, re.I):
            if re.match(r"Transferencias de Capital", o, re.I): cap += v
            k = corta(limpo(r.get("alinea")), 80) or "Sem informação"; tr[k] = tr.get(k, 0) + v
    transf = {"cap": ri(cap), "top": [[k, ri(v)] for k, v in sorted(tr.items(), key=lambda kv: -kv[1])[:10]]}
    # folha mês a mês
    pm = {}; ult = 0; cargos_u = sec_u = None
    for m in range(1, um + 1):
        S = get(host, "servidores", ano=ANO, mes=m)
        if S is None: print("Fase 3: folha do mês %d não respondeu; mantido." % m); return None
        if not S: continue
        mes, cargos, sec = folha(S)
        pm[str(m)] = {k: [mes[k][0], ri(mes[k][1])] for k in VK}
        ult, cargos_u, sec_u = m, cargos, sec
    if not ult: print("Fase 3: sem folha; mantido."); return None
    todos = [[c, n, ri(f), k] for k in VK for c, (n, f) in cargos_u[k].items()]
    tf = sorted(todos, key=lambda x: -x[2])[:10]; tq = sorted(todos, key=lambda x: -x[1])[:10]
    cg = {k: {"nc": len(cargos_u[k]),
              "F": [[c, n, ri(f)] for c, (n, f) in sorted(cargos_u[k].items(), key=lambda kv: -kv[1][1])[:10]],
              "Q": [[c, n, ri(f)] for c, (n, f) in sorted(cargos_u[k].items(), key=lambda kv: -kv[1][0])[:10]]}
          for k in VK if cargos_u[k]}
    cg["T"] = {"nc": None, "F": tf, "Q": tq}
    sa = sorted(sec_u.items(), key=lambda kv: -kv[1]["f"])
    pes = {"mes": pm, "topFolha": [[a, n, f] for a, n, f, k in tf], "topQtd": [[a, n, f] for a, n, f, k in tq], "cargos": cg,
           "secAll": [[s, v["n"], ri(v["f"]), {k: [x[0], ri(x[1])] for k, x in v["v"].items()}] for s, v in sa],
           "sec": [[s, v["n"], ri(v["f"]), v["v"].get("C", [0, 0])[0]] for s, v in sa[:10]]}
    # serviços contínuos: dez maiores contratos em vigor de serviço ou locação (a partir de ibatiba.json)
    cont = []
    for c in D.get("ctr", []):
        if c[5] == "V" and re.search(r"SERVI|LOCA", semac(c[3]).upper()) and not re.search(r"OBRA|ENGENHARIA", semac(c[3]).upper()) and not re.search(r"REGISTRO DE PRECOS|\bATA\b", semac(c[4]).upper()):
            cont.append([corta(c[4], 70), c[2], c[0], c[6]])
        if len(cont) == 10: break
    P = {"gerado": hoje.isoformat(), "fonte": "Portal da Transparência de Ibatiba (liquidações, pagamentos, servidores e receitas) %d" % ANO,
         "mesFolha": ult, "mesUm": um, "elem": {"rows": rows, "grupos": grupos, "totMes": totMes}, "pessoal": pes,
         "sub": sub, "obras": obras, "inv": invB, "cus": cusB, "gestao": P_old.get("gestao", {}), "cont": cont, "transf": transf}
    # travas
    tl = sum(totMes)
    if abs(sum(r[1] for r in rows) - tl) > um * 2: print("Fase 3: elementos não fecham com o total; mantido."); return None
    for i in range(um):
        if abs(sum(rw[2][i] for rw in rows) - totMes[i]) > len(rows): print("Fase 3: mês %d não fecha; mantido." % (i + 1)); return None
    if abs(sum(sum(g) for g in grupos.values()) - tl) > um * 4: print("Fase 3: grupos não fecham com o total; mantido."); return None
    if abs(sum(sub["mes"].values()) - sub["tot"]) > um or abs(sum(obras["mes"].values()) - obras["tot"]) > um:
        print("Fase 3: subvenções ou obras não fecham; mantido."); return None
    try:
        liqD = sum(x[3] for x in D["mensal"][:um])
        if abs(tl - liqD) / max(liqD, 1) > 0.002 and um == len(D["mensal"]):
            print("Fase 3: liquidado difere da série mensal (%s contra %s); mantido." % (tl, ri(liqD))); return None
    except Exception: pass
    ant = P_old.get("elem", {}).get("totMes", [])
    for i in range(min(3, len(ant), um)):
        if ant[i] and abs(totMes[i] - ant[i]) / ant[i] > 0.002:
            print("Fase 3: série mudou (mês %d: %s contra %s); mantido." % (i + 1, totMes[i], ant[i])); return None
    anp = P_old.get("pessoal", {}).get("mes", {})
    for m in ("1", "2", "3"):
        if m in anp and m in pm:
            for k in VK:
                if anp[m].get(k) and anp[m][k][0] != pm[m][k][0]:
                    print("Fase 3: vínculos %s do mês %s mudaram (%d contra %d); mantido." % (k, m, pm[m][k][0], anp[m][k][0])); return None
    print("Fase 3 ok: %d elementos, folha até o mês %d, subvenções R$ %d, obras R$ %d." % (len(rows), ult, sub["tot"], obras["tot"]))
    return P
