// AI 백체크 화면 스크립트. site/data/*.json 만 읽는다. API 키는 여기에 없다.
//
// Variant 장면을 끼우는 법 (자세한 목록은 docs/ui-slots.md)
//   - <template data-tpl="이름"> 안의 마크업을 장면 HTML로 바꾼다.
//   - 값이 들어갈 요소에 data-field="경로" 를 붙인다. 예: data-field="counts.lookalike"
//   - 상태 색이 필요한 요소에 data-status-of="경로" 를 붙이면 data-status 속성이 생긴다.
//   - 목록이 들어갈 자리에 data-list="이름" 을 붙인다.
{
  const get = (o, path) => path.split(".").reduce((v, k) => (v == null ? v : v[k]), o);

  // 템플릿 하나를 복제해 값을 채운다. 값은 모두 textContent 로 넣는다.
  function fill(name, data) {
    const t = document.querySelector(`template[data-tpl="${name}"]`);
    if (!t) return document.createComment(`template ${name} 없음`);
    const el = t.content.firstElementChild.cloneNode(true);
    const all = [el, ...el.querySelectorAll("*")];
    for (const n of all) {
      const d = n.dataset;
      if (d.field) {
        const v = get(data, d.field);
        n.textContent = v == null || v === "" ? (d.empty ?? "") : String(v);
      }
      if (d.statusOf) n.dataset.status = get(data, d.statusOf) ?? "none";
      if (d.widthOf) n.style.width = `${Math.round((get(data, d.widthOf) || 0) * 100)}%`;
      if (d.hrefOf) n.href = get(data, d.hrefOf) ?? "#";
      if (d.idOf) n.id = get(data, d.idOf) ?? "";
    }
    return el;
  }

  function list(root, name, items, tplName) {
    for (const box of root.querySelectorAll(`[data-list="${name}"]`)) {
      box.replaceChildren(...(items || []).map((x) => fill(tplName, x)));
    }
  }

  function slot(name) {
    return document.querySelector(`[data-slot="${name}"]`);
  }

  async function load(path) {
    const res = await fetch(path, { cache: "no-store" });
    if (!res.ok) throw new Error(`${path} ${res.status}`);
    return res.json();
  }

  function showMeta(meta) {
    const s = slot("sample");
    if (s && meta.is_sample) s.hidden = false;
    else if (s) s.remove(); // 숨기기만 하면 미리 그린 HTML의 글자로 남는다
    const m = slot("meta");
    if (m) {
      const made = meta.generated_at ? meta.generated_at.slice(0, 16).replace("T", " ") : "";
      // 다시 열 이유: GenRank 는 일요일 새벽에 새 주를 끝내고 이 화면은 월요일에 따라간다
      m.textContent = [meta.week_start && `기준 주 ${meta.week_start}`, !meta.is_sample && "매주 월요일 갱신"]
        .filter(Boolean).join(" · ");
      if (made) m.title = `만든 시각 ${made}`;
    }
  }

  function fail(err) {
    console.error(err);
    if (document.body.dataset.rendered === "1") return; // 미리 그린 내용이 있으면 그대로 둔다
    const box = slot("main");
    const local = location.protocol === "file:";
    if (box) {
      box.replaceChildren(fill("error", {
        message: local
          ? "파일을 바로 열면 데이터를 읽지 못합니다. 저장소 폴더에서 python3 -m http.server -d site 를 실행한 뒤 http://localhost:8000 으로 여세요."
          : `데이터를 불러오지 못했습니다. (${err.message})`,
      }));
    }
  }

  const pct = (x) => `${Math.round((x || 0) * 100)}%`;
  const SCOPE = { brand: "이 브랜드가 나온 답의 출처", category: "카테고리 전체 출처 (브랜드별 출처가 없을 때)", none: "출처 정보 없음" };

  // ---- 화면 1: 카테고리 목록 ----
  async function renderIndex() {
    const data = await load("data/index.json");
    showMeta(data.meta);
    const box = slot("categories");
    // 미리 그린 배포본에는 카테고리마다 HTML 파일(c.page)이 있다
    // 공식 사이트를 몰라 판단하지 않은 칸은 목록에서 빼고 카테고리 머리에 한 번만 센다
    const cats = data.categories.map((c) => ({
      ...c, href: c.page || `category.html#${c.id}`, anchor_id: `c-${c.id}`, anchor: `#c-${c.id}`,
      known: c.counts.brands - (c.counts.website_missing ?? 0),
      top: c.top.map((t) => (t.lookalike?.status === "none" ? { ...t, lookalike: {} } : t)),
    }));
    const week = slot("week");
    if (week && data.meta.totals) week.replaceChildren(weekCards(data, cats));
    const side = slot("side");
    if (side) side.replaceChildren(...cats.map((c) => fill("side-link", c)));
    findBrands(cats);
    const cards = cats.map((c) => {
      const el = fill("category", c);
      list(el, "top", c.top, "top-brand");
      return el;
    });
    box.replaceChildren(...(cards.length ? cards : [fill("empty", {})]));
    document.body.dataset.rendered = "1";
  }

  // 카테고리 상세에서 그 브랜드를 펼치는 주소. 미리 그릴 때 주소가 박히지 않게 상대 주소로 만든다
  function brandHref(catHref, rank) {
    const [path, hash] = catHref.split("#");
    return `${path}?b=${rank}${hash ? `#${hash}` : ""}`;
  }

  // 이번 주 점검 결과 + 이번 주 눈여겨볼 것
  function weekCards(data, cats) {
    const byId = Object.fromEntries(cats.map((c) => [c.id, c]));
    const watch = (data.watch || []).filter((w) => byId[w.category_id])
      .map((w) => ({ ...w, href: brandHref(byId[w.category_id].href, w.rank) }));
    // 닮은꼴 0곳은 실패가 아니라 이번 주 점검 결과다. 다만 검사한 범위 안에서만 그렇다고 말한다
    const t = data.meta.totals;
    const verdict = t.lookalike
      ? { verdict: `닮은꼴 출처 ${t.lookalike}곳: 카테고리에서 확인하세요`, verdict_tone: "warn" }
      : { verdict: "검사한 범위에서는 이상 없음", verdict_tone: "good" };
    const el = fill("week", { ...t, ...verdict });
    list(el, "watch", watch, "watch-item");
    if (!watch.length) {
      const none = Object.assign(document.createElement("li"), { className: "empty", textContent: "이번 주에는 눈여겨볼 변화가 없습니다." });
      el.querySelector('[data-list="watch"]').append(none);
    }
    return el;
  }

  // 브랜드 이름으로 찾아 그 카테고리 상세의 그 브랜드로 간다 (?b=순위).
  // 후보는 datalist 에 둔다. 미리 그린 HTML 에도 들어 있어서 데이터를 받기 전에 찾아도 된다.
  function findBrands(cats) {
    const dl = slot("brand-list");
    if (!dl) return;
    dl.replaceChildren(...cats.flatMap((c) => (c.names || c.top).map((b) => {
      const o = Object.assign(document.createElement("option"), { value: `${b.name} · ${c.name}` });
      o.dataset.name = b.name.toLowerCase();
      o.dataset.href = brandHref(c.href, b.rank);
      return o;
    })));
  }

  function onFind(ev) {
    ev.preventDefault();
    const form = ev.currentTarget;
    const raw = form.q.value.trim();
    const q = raw.toLowerCase();
    if (!q) return;
    const opts = [...document.querySelectorAll("#brand-list option")];
    const hit = opts.find((o) => o.value.toLowerCase() === q) || opts.find((o) => o.dataset.name === q)
      || opts.find((o) => o.dataset.name.includes(q));
    if (hit) location.href = hit.dataset.href;
    else slot("find-msg").textContent = opts.length
      ? `"${raw}": 이번 주 카테고리별 상위 10개에 없습니다.`
      : "브랜드 목록을 불러오는 중입니다. 잠시 뒤 다시 눌러 주세요.";
  }

  // 찾은 브랜드를 펼치고 그 자리로 간다. 미리 그린 화면에서도 데이터를 받기 전에 한다.
  function openWanted() {
    const want = Number(new URLSearchParams(location.search).get("b")) || 0;
    const el = want && document.getElementById(`b-${want}`);
    if (!el) return;
    for (const d of document.querySelectorAll("details.brand[open]")) d.open = false;
    el.open = true;
    el.scrollIntoView({ block: "start" });
  }

  // ---- 화면 2: 카테고리 상세 ----
  async function renderDetail() {
    // 주소의 #id, 없으면 미리 그린 페이지에 적어 둔 id
    const id = location.hash.slice(1) || document.body.dataset.category || "";
    if (!/^[a-z0-9-]+$/.test(id)) {
      location.href = "index.html";
      return;
    }
    const [index, d] = await Promise.all([load("data/index.json"), load(`data/c/${id}.json`)]);
    showMeta(index.meta);
    document.title = `${d.category.name} · AI 백체크`;
    document.body.dataset.category = id;
    const desc = document.querySelector('meta[name="description"]');
    if (desc) {
      const n = d.counts;
      desc.content = `${d.category.name}: 브랜드 ${n.brands}개, 출처 도메인 ${n.domains}곳 중 공식 ${n.official}곳, 닮은꼴 ${n.lookalike}곳.`;
    }

    const head = slot("category");
    head.replaceChildren(fill("category-head", d));
    const tiles = slot("tiles");
    if (tiles) tiles.replaceChildren(fill("tiles", d));

    const brands = d.brands.map((b, i) => {
      const consensus = b.checks.find((c) => c.id === "consensus") || {};
      const models = (consensus.detail?.models || []).map((m) => ({
        // 언급률로 색을 고른다: 절반 이상 초록, 그보다 적으면 노랑, 없으면 회색. AI마다 차이가 한눈에 보이게
        ...m, state: !m.rate ? "none" : m.rate >= 0.5 ? "good" : "mid",
        rate_text: m.rate == null ? "기록 없음" : `${pct(m.rate)} 언급`,
      }));
      const el = fill("brand", {
        ...b,
        official: b.official_domains.length ? b.official_domains.join(", ") : "GenRank 데이터에 공식 도메인이 없음",
        scope_note: SCOPE[b.source_scope] || "",
      });
      list(el, "chips", b.checks.filter((c) => c.status !== "info"), "chip");
      list(el, "checks", b.checks, "check");
      list(el, "models", models, "model");
      list(el, "sources", b.sources, "source-row");
      el.id = `b-${b.rank}`;
      if (i === 0) el.open = true; // 첫 브랜드는 펼쳐 둔다. 찾아온 브랜드가 있으면 openWanted 가 바꾼다
      return el;
    });
    slot("brands").replaceChildren(...brands);
    openWanted();

    const shares = d.type_shares.map((t) => ({ ...t, pct: pct(t.share) }));
    list(document, "type_shares", shares, "type-bar");
    list(document, "type_legend", shares, "type-legend");
    const rows = d.domains.map((x) => ({
      ...x,
      who: x.brands.map((h) => `${h.name}: ${h.reason_ko}`).join(" · "),
    }));
    list(document, "domains", rows, "domain-row");
    document.body.dataset.rendered = "1";
  }

  // ---- 판정 방법: 정확도 측정 결과 ----
  async function renderAbout() {
    try {
      const { meta } = await load("data/index.json");
      if (meta.totals) {
        const source_note = meta.is_sample
          ? "가짜 데이터 기준입니다. 실제 숫자는 GenRank 데이터로 빌드하면 나옵니다."
          : `GenRank.com 기준 주 ${meta.week_start} 데이터입니다.`;
        slot("findings").replaceChildren(fill("findings", { ...meta.totals, source_note }));
      }
    } catch (err) {
      console.warn(err); // 목록 데이터가 없으면 안내 글을 그대로 둔다
    }
    const box = slot("eval");
    try {
      const res = await load("data/eval.json");
      const KO = { official: "공식", lookalike: "닮은꼴", unknown: "판단 보류", other: "닮지 않음" };
      const sets = res.sets.map((r) => {
        const m = r.metrics;
        const el = fill("eval-set", {
          title: `${r.title}: ${r.note}`,
          p: pct(m.lookalike_precision),
          r: pct(m.lookalike_recall),
          f1: m.lookalike_f1.toFixed(3),
          cases: m.cases,
          note: `전체 정확도 ${pct(m.accuracy)} · 알려진 공식 도메인을 공식으로 본 비율 ${pct(m.known_official_kept)} · ` +
            `판단 보류가 맞는 사례에서 보류 ${pct(m.abstain_recall)} · 틀린 사례 ${r.misses.length}건 (${res.date} 측정)`,
        });
        list(el, "misses", r.misses.map((x) => ({ ...x, label_ko: KO[x.label], pred_ko: KO[x.pred] })), "miss");
        return el;
      });
      if (sets.length) box.replaceChildren(...sets);
    } catch (err) {
      console.warn(err); // 측정 결과가 없으면 안내 글을 그대로 둔다
    }
    document.body.dataset.rendered = "1";
  }

  const page = document.body.dataset.page;
  const run = page === "detail" ? renderDetail : page === "about" ? renderAbout : renderIndex;
  slot("find")?.addEventListener("submit", onFind);
  if (page === "detail") openWanted();
  run().catch(fail);
  if (page === "detail") addEventListener("hashchange", () => renderDetail().catch(fail));
}
