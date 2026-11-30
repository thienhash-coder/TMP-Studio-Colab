"""Ghép nhận dạng giọng nói (thời gian từng từ) với phụ đề gốc đọc bằng OCR.

OCR-first: chữ của câu lấy từ phụ đề trên màn hình trước (nhà làm phim tự gõ -> chữ
chuẩn, ranh giới câu chuẩn), rồi dùng từng chữ ASR để chỉnh giờ cho khớp giọng nói
thật: mỗi từ ASR được khớp với chữ màn hình theo thứ tự, câu lấy đoạn chữ màn hình
mà từ của nó khớp được, giờ lấy từ từ đầu tới từ cuối. Chữ Whisper nghe sót (vd.
"吵" của "吵死了", "还" của "还真馋") được bù từ chữ màn hình; từ nói trước khi
phụ đề hiện cũng được gắn vào câu đó. Các từ không có phụ đề đi kèm thì ngắt câu
như bình thường.

Câu sub gốc nào ASR không nghe được chữ nào (model điếc, tiếng nhỏ, nhạc át) thì bù bằng chính chữ
OCR trên màn hình (src="ocr"), để câu chuyện không bị mất đoạn. Chỉ bù khi câu đó chưa bị câu ASR
nào phủ quá nửa, và chỉ lấy chữ trông như lời thoại. Khi bù, các mảnh ASR nghe nhầm thuộc về
câu đó bị xóa để câu đúng thay thế hẳn (khỏi đọc trùng cả sai lẫn đúng); một câu bị tách
thành nhiều mảnh bởi khoảng lặng dài thì gộp lại thành một câu sau khi đã bù OCR (chỉ gộp
khi các mảnh ghép lại đúng bằng chữ màn hình và không chen câu nào khác ở giữa).
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from .asr import resegment
from .models import Segment
from .util import log


def _event_of(mid: float, events: list[dict], tol: float = 0.25) -> int | None:
    best, best_d = None, None
    for i, e in enumerate(events):
        if e["start"] - tol <= mid <= e["end"] + tol:
            d = 0.0 if e["start"] <= mid <= e["end"] else min(abs(mid - e["start"]), abs(mid - e["end"]))
            if best_d is None or d < best_d:
                best, best_d = i, d
        elif e["start"] - tol > mid:
            break
    return best


FINAL_PARTICLES = set("吗吧呢啊呀啦嘛哦哈呗")

# Độ cải thiện độ giống tối thiểu để _refine dời một chữ sang câu kề bên. Trước đây chỉ cần
# hơn 0 một chút là dời -> chữ "老," lúc 44.42s bị xếp nhầm vào câu trước ("原来是一只狗崽子。")
# chỉ vì độ giống tăng 0,015, rồi câu đó bị tách thành "老" + "是老。" (lồng tiếng lặp hai lần).
# Chữ "这是" lúc 13.32s chuyển sang câu sau với độ cải thiện 0,41 thì vẫn chuyển bình thường.
REFINE_MARGIN = 0.05

# Khoảng lặng tối đa giữa hai chữ trong cùng một câu phụ đề. Whisper đôi khi đặt nhầm
# một chữ nghe nhầm (vd. "这是" lúc 13.32s) chung nhóm với câu thật nói sau đó 10 giây
# (vd. "啥东西?" lúc 23.36s) -> một câu hiện dài cả chục giây. Ngắt nhóm khi lặng >= 1 giây:
# một lượt lời thật gần như không bao giờ ngừng quá 1 giây giữa các chữ, còn chữ nghe nhầm
# hay câu khác xen vào thì cách nhau xa hơn nhiều. Lớn hơn pause_split (0,45s) để không
# tách câu có khoảng ngừng diễn cảm ngắn.
GAP_SPLIT = 1.0


def _norm(s: str) -> str:
    return re.sub(r"\W", "", s)


def _sim(a: str, b: str) -> float:
    a, b = _norm(a), _norm(b)
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def _core_spans(screen_core: str, word_cores: list[str]) -> list[tuple[int | None, int | None, int]]:
    """Khớp từng chữ của các từ ASR với chữ trên màn hình, theo thứ tự (OCR-first).

    Trả về cho mỗi từ (c0, c1, n): khoảng chữ nửa mở [c0, c1) trong screen_core mà
    từ đó khớp được, và n là số chữ của từ đã khớp; (None, None, 0) nếu từ không
    khớp chữ nào (nghe nhầm / nghe thừa). Dùng SequenceMatcher trên chuỗi chữ đã
    bỏ dấu câu, nên chữ nghe sót hay nghe thừa đều xử lý được: chỉ những chữ khớp
    mới được gán, chữ sót thì để trống để bước sau bù từ chữ màn hình.
    """
    cand = "".join(word_cores)
    if not screen_core or not cand:
        return [(None, None, 0)] * len(word_cores)
    starts: list[int] = []
    pos = 0
    for wc in word_cores:
        starts.append(pos)
        pos += len(wc)
    cand_to_screen: dict[int, int] = {}
    for a, b, size in SequenceMatcher(None, screen_core, cand).get_matching_blocks():
        for k in range(size):
            cand_to_screen[b + k] = a + k
    out: list[tuple[int | None, int | None, int]] = []
    for i, wc in enumerate(word_cores):
        s0, s1 = starts[i], starts[i] + len(wc)
        hits = [cand_to_screen[j] for j in range(s0, s1) if j in cand_to_screen]
        out.append((min(hits), max(hits) + 1, len(hits)) if hits else (None, None, 0))
    return out


def _screen_span_text(screen: str, core_len: int, c0: int, c1: int) -> str:
    """Lấy đoạn chữ màn hình tương ứng với khoảng chữ core [c0, c1) (kèm dấu câu trong khoảng).

    core là _norm(screen) (chỉ còn ký tự chữ/số); đoạn trả về cắt từ chữ core đầu
    tới chữ core cuối, giữ nguyên dấu câu xen giữa. Chạm đầu/cuối câu thì lấy luôn
    dấu câu ở đầu/cuối (vd. "别动孩子。" giữ dấu 。).
    """
    idx = [i for i, ch in enumerate(screen) if re.match(r"\w", ch, re.UNICODE)]
    if not idx or c0 >= len(idx) or c1 <= 0:
        return ""
    a = 0 if c0 <= 0 else idx[c0]
    b = len(screen) if c1 >= len(idx) else idx[c1 - 1] + 1
    return screen[a:b]


def _rescue_orphans(groups: list[tuple[int | None, list[tuple]]], events: list[dict]) -> list[tuple[int | None, list[tuple]]]:
    """Gắn từ không có phụ đề (ev=None) vào sự kiện kề bên khi chữ khớp phần còn thiếu.

    Một từ nói trước khi phụ đề hiện (vd. "还" lúc 63,73s, phụ đề "还真馋" tới 64,75s
    mới hiện) không gắn được sự kiện nào bằng giờ giữa, nhưng chữ của nó khớp đúng
    phần đầu còn thiếu của chữ màn hình -> đưa nó vào nhóm của sự kiện đó để câu
    thành đầy đủ, thay vì để nó thành một mảnh riêng rồi lồng lặp lại.
    Chỉ gắn khi chữ khớp đúng và giờ kề nhau (trong 3 giây) để khỏi gán nhầm.
    """
    groups = [(ev, list(ws)) for ev, ws in groups]
    for _round in range(3):
        changed = False
        # Phần đầu/cuối chữ màn hình mà mỗi nhóm sự kiện còn thiếu (chưa có từ nào khớp).
        missing: dict[int, tuple[str, str]] = {}
        for gi, (ev, ws) in enumerate(groups):
            if ev is None or not ws:
                continue
            core = _norm(events[ev]["text"])
            spans = _core_spans(core, [_norm(w[2]) for w in ws])
            hit = [c for c in spans if c[0] is not None]
            if not hit:
                missing[gi] = (core, "")
            else:
                missing[gi] = (core[:min(c[0] for c in hit)], core[max(c[1] for c in hit):])
        gi = 0
        while gi < len(groups):
            ev, ws = groups[gi]
            if ev is not None or not ws:
                gi += 1
                continue
            # Nhóm mồ côi: thử gắn đuôi của nó vào sự kiện SAU (phần đầu thiếu),
            # và đầu của nó vào sự kiện TRƯỚC (phần cuối thiếu).
            core_ws = [_norm(w[2]) for w in ws]
            # --- gắn vào sự kiện sau: đuôi nhóm mồ côi == phần đầu thiếu ---
            if gi + 1 < len(groups) and groups[gi + 1][0] is not None:
                lead, _ = missing.get(gi + 1, ("", ""))
                if lead:
                    acc = ""
                    k = len(ws)
                    while k > 0 and len(acc) < len(lead):
                        acc = core_ws[k - 1] + acc
                        k -= 1
                    if acc == lead and ws[-1][1] >= float(events[groups[gi + 1][0]]["start"]) - 3.0:
                        groups[gi + 1][1][:0] = ws[k:]
                        del ws[k:]
                        changed = True
            # --- gắn vào sự kiện trước: đầu nhóm mồ côi == phần cuối thiếu ---
            if ws and gi > 0 and groups[gi - 1][0] is not None:
                _, trail = missing.get(gi - 1, ("", ""))
                if trail:
                    acc = ""
                    k = 0
                    while k < len(ws) and len(acc) < len(trail):
                        acc += core_ws[k]
                        k += 1
                    if acc == trail and ws[0][0] <= float(events[groups[gi - 1][0]]["end"]) + 3.0:
                        groups[gi - 1][1].extend(ws[:k])
                        del ws[:k]
                        changed = True
            if not ws:
                del groups[gi]
                continue
            gi += 1
        if not changed:
            break
    return [(ev, ws) for ev, ws in groups if ws]


def _refine(groups: list[tuple[int | None, list[tuple]]], events: list[dict], reach: int = 4) -> None:
    """Sub gốc hiện sớm/muộn hơn lời nói một chút -> dời ranh giới giữa 2 câu liền nhau (±reach từ)
    sao cho chữ ASR mỗi bên khớp nhất với chữ trên màn hình của câu đó."""
    for gi in range(len(groups) - 1):
        (ea, a), (eb, b) = groups[gi], groups[gi + 1]
        if ea is None or eb is None or not a or not b:
            continue
        ta, tb = events[ea]["text"], events[eb]["text"]
        ws = a + b

        def score(k: int) -> float:
            sc = _sim("".join(w[2] for w in ws[:k]), ta) + _sim("".join(w[2] for w in ws[k:]), tb)
            if _norm(ws[k][2])[:1] in FINAL_PARTICLES:   # câu không mở đầu bằng trợ từ cuối câu (吗, 吧, 呢...)
                sc -= 0.3
            return sc

        best_k, best = len(a), score(len(a))
        for k in range(max(1, len(a) - reach), min(len(ws) - 1, len(a) + reach) + 1):
            sc = score(k)
            if sc > best + REFINE_MARGIN:    # chỉ dời khi khớp rõ hơn, không dời vì hơn một chút
                best, best_k = sc, k
        groups[gi], groups[gi + 1] = (ea, ws[:best_k]), (eb, ws[best_k:])


def _looks_like_dialogue(text: str) -> bool:
    """Chữ OCR có giống một câu thoại không: còn chữ sau khi bỏ dấu câu, chủ yếu là chữ Hán/chữ cái/số."""
    t = _norm(text)
    if not t:
        return False
    ok = sum(1 for ch in t if ch.isalnum())
    return ok >= max(1, int(len(t) * 0.7))


def _split_screen_text(text: str, max_chars: int) -> list[str]:
    """Chia chữ trên màn hình thành từng đoạn <= max_chars (câu sub đứng yên quá lâu)."""
    text = "".join(text.split())
    if len(text) <= max_chars:
        return [text] if text else []
    out: list[str] = []
    cur = ""
    for ch in text:
        cur += ch
        if len(cur) >= max_chars:
            out.append(cur)
            cur = ""
    if cur:
        out.append(cur)
    return out


def _free_span(st: float, en: float, spans: list[tuple[float, float]]) -> tuple[float, float]:
    """Khoảng trống dài nhất trong [st, en] sau khi trừ đi các câu đã có.

    Một mảnh chữ ASR (vd. "明", "点点" của lời kêu gọi like) có thể rơi giữa giờ của câu thoại
    thật -> câu bù chỉ lấy phần giờ còn trống dài nhất, không chồng lên câu nào.
    """
    bounds = {st, en}
    for a, b in spans:
        if b <= st or a >= en:
            continue
        bounds.add(max(st, a))
        bounds.add(min(en, b))
    pts = sorted(bounds)
    best = (st, st)
    for x, y in zip(pts, pts[1:]):
        mid = (x + y) / 2
        if any(a <= mid <= b for a, b in spans):
            continue
        if y - x > best[1] - best[0]:
            best = (x, y)
    return best


def _split_gaps(ws: list[tuple], gap: float = GAP_SPLIT) -> list[list[tuple]]:
    """Chia dãy từ thành từng cụm, ngắt khi hai chữ liên tiếp cách nhau >= gap giây."""
    runs: list[list[tuple]] = []
    cur: list[tuple] = []
    for w in ws:
        if cur and w[0] - cur[-1][1] >= gap:
            runs.append(cur)
            cur = []
        cur.append(w)
    if cur:
        runs.append(cur)
    return runs


def _ocr_fallback(out: list[Segment], events: list[dict], acfg, covered: set[int]) -> tuple[int, int]:
    """Bù câu từ chữ trên màn hình cho những câu sub gốc mà ASR không nghe được.

    Chỉ bù khi sự kiện sub KHÔNG có trong `covered` — tức là chữ Whisper gán cho câu đó
    không giống chữ trên màn hình (độ giống < 0,6): nghe sót hẳn, hoặc chỉ nghe được mảnh
    vụn không liên quan (vd. "明" của lời kêu gọi like). Câu nào Whisper đã nghe được phần
    lớn thì không bù, để khỏi đọc trùng câu đó hai lần (vd. nghe được "不给" thì không bù
    thêm "呵不给", nghe được "啥东西?" thì không bù thêm "这这是啥东西").

    Khi bù, các mảnh ASR nghe nhầm thuộc về câu này (vd. "何妖头" của "禾丫头山匪不可信",
    "我就收拾" của "我就说说") bị xóa trước, để câu đúng thay thế hẳn thay vì đọc cả sai
    lẫn đúng, và để câu bù lấy được đủ giờ (mảnh sai che kín giờ câu thì câu bù không có
    chỗ mà vào, vd. "收我收头不收匪" che mất "这个是我熟偷不熟匪"). Chỉ xóa mảnh có chữ
    trên màn hình trùng với câu này và giờ nằm trong giờ câu (±1s); và chỉ xóa khi sau
    khi xóa vẫn còn chỗ trống >= 0,3s để bù — nếu không thì giữ nguyên mảnh ASR (thà đọc
    chữ sai còn hơn mất hẳn câu).

    Giờ của câu bù là khoảng trống dài nhất trong giờ sub hiện trên màn hình (trừ đi các
    câu đã có) để không chồng lên nhau; câu dài thì chia nhỏ theo tỉ lệ số chữ. Câu bù
    được đánh dấu src="ocr" để xem lại trong Studio.

    Trả về (số câu bù thêm, số mảnh ASR nghe nhầm đã xóa).
    """
    max_chars = int(acfg.max_chars)
    spans = sorted((s.start, s.end) for s in out)
    added = 0
    removed = 0
    for i, e in enumerate(events):
        st, en = float(e["start"]), float(e["end"])
        screen = (e.get("text") or "").strip()
        if not _looks_like_dialogue(screen):
            continue
        dur = en - st
        if dur < 0.3:
            continue
        if i in covered:
            continue                      # Whisper đã nghe được câu này -> không bù
        drop = {id(s) for s in out
                if getattr(s, "src", "asr") == "asr" and s.ocr == screen
                and st - 1.0 <= (s.start + s.end) / 2 <= en + 1.0}
        if drop:
            trial = [s for s in out if id(s) not in drop]
            fst, fen = _free_span(st, en, sorted((s.start, s.end) for s in trial))
            if fen - fst >= 0.3:
                removed += len(drop)
                out[:] = trial
                spans = sorted((s.start, s.end) for s in out)
        st, en = _free_span(st, en, spans)
        if en - st < 0.3:
            continue
        # Giới hạn độ dài theo số chữ, neo vào cuối khoảng trống (xem docstring).
        cap = max(1.2, len("".join(screen.split())) * 0.5)
        if en - st > cap:
            st = en - cap
        chunks = _split_screen_text(screen, max_chars)
        total = sum(len(c) for c in chunks) or 1
        at = st
        for ch in chunks:
            d = (en - st) * len(ch) / total
            out.append(Segment(id=0, start=round(at, 3), end=round(at + d, 3),
                               text=ch, ocr=screen, src="ocr"))
            at += d
            added += 1
        spans.append((st, en))
        spans.sort()
    return added, removed


def _merge_screen_fragments(out: list[Segment], acfg) -> int:
    """Gộp các mảnh ASR tách ra từ cùng một câu phụ đề thành một câu (bước sau bù OCR).

    Một câu trên màn hình bị tách thành nhiều mảnh vì người nói ngừng lâu giữa chừng
    (vd. "别" ... "动孩子。" của "别动孩子", "干" ... "肉" của "干肉", "老" ... "虎"
    của "老虎"): mỗi mảnh lại được dịch riêng nên câu bị xé làm đôi, mảnh đầu chỉ còn
    một chữ ("Đừng").

    Các mảnh ngắn (<= 2 chữ) đã được gộp ngay trong vòng lặp nhóm (trước khi bù OCR);
    bước này gộp nốt các mảnh dài hơn còn sót. Chạy SAU khi đã bù OCR, và chỉ gộp các
    mảnh LIỀN NHAU trong danh sách đã sắp xếp (không có câu nào khác chen giữa) mà ghép
    lại đúng bằng chữ trên màn hình, với cả câu không trải quá dài (<= max_duration).
    Nhờ chạy sau bù OCR mà hai trường hợp xấu tự loại nhau: một cụm dài tự thành câu
    (vd. "都" + "绑了谁推车") không gộp được vì câu bù OCR đã chen vào giữa hai mảnh;
    hai mảnh cách nhau cả chục giây (vd. "有" ... "东西" cách 8,8s) cũng vậy, và còn
    bị chặn bởi giới hạn độ dài.

    Mảnh đầu câu có thể nằm NGOÀI giờ phụ đề hiện trên màn hình (vd. "别" nói lúc
    0,0-0,7s nhưng phụ đề "别动孩子" chỉ hiện từ 1,65s): mảnh đó không gắn được với
    sự kiện nào nên ocr rỗng, và bước gộp cũ bỏ qua nó vì đòi các mảnh cùng ocr.
    Bước này cho phép mảnh ocr rỗng tham gia vào dãy gộp, miễn là toàn dãy ghép lại
    đúng bằng chữ màn hình — chữ màn hình chính là bằng chứng mảnh đó thuộc câu này,
    còn một chữ lạc chen vào thì ghép lại sẽ thừa chữ nên không gộp nhầm.
    """
    max_dur = float(getattr(acfg, "max_duration", 6.0))
    merged = 0
    i = 0
    while i < len(out):
        s = out[i]
        if getattr(s, "src", "asr") != "asr":
            i += 1
            continue
        # Chữ màn hình chung X của dãy: lấy từ câu đầu tiên có ocr khác rỗng
        # (câu đầu dãy có thể ocr rỗng vì nói trước khi phụ đề hiện).
        x = s.ocr or None
        if x is None:
            k = i + 1
            while k < len(out):
                t = out[k]
                if getattr(t, "src", "asr") != "asr":
                    break
                if t.ocr:
                    x = t.ocr
                    break
                k += 1
            if x is None:
                i += 1
                continue
        # Dãy tối đa: các câu asr liên tiếp có ocr == X hoặc ocr == "".
        j = i
        while j < len(out):
            t = out[j]
            if getattr(t, "src", "asr") != "asr":
                break
            if t.ocr and t.ocr != x:
                break
            j += 1
        # Trong dãy [i, j), tìm dãy con liên tiếp >= 2 câu ghép lại đúng bằng X
        # (thử từ trái sang, dãy dài trước): chỉ dãy con đó mới gộp, phần thừa
        # (vd. chữ lạc "啊" ở cuối) để nguyên.
        run = out[i:j]
        done = False
        for a in range(len(run)):
            for b in range(len(run), a + 1, -1):
                if b - a < 2:
                    continue
                sub = run[a:b]
                joined = "".join(y.text for y in sub)
                span = sub[-1].end - sub[0].start
                if _norm(joined) == _norm(x) and span <= max_dur:
                    out[i + a].text = joined
                    out[i + a].end = sub[-1].end
                    out[i + a].ocr = x
                    del out[i + a + 1:i + b]
                    merged += 1
                    done = True
                    break
            if done:
                break
        # Gộp xong thì xét lại từ chỗ cũ (danh sách đã ngắn đi); không gộp được
        # thì chỉ tiến lên một câu, KHÔNG bỏ qua cả dãy: một mảnh ocr rỗng trong dãy
        # (vd. "还" sau câu "啥肉?") có thể là đầu của câu sau, phải được xét lại từ
        # chính nó thì mới gộp được với "真馋" thành "还真馋". Bỏ qua cả dãy làm mảnh
        # đó mất cơ hội gộp (lỗi PR #31: thử riêng thì gộp đúng, chạy thật thì không).
        i = i if done else i + 1
    return merged


def fuse(words: list[tuple], events: list[dict], acfg) -> list[Segment]:
    """words: (start, end, text, brk); events: [{start, end, text}] (đã sắp theo thời gian).

    Câu sub gốc không có chữ ASR nào thì bù bằng chữ OCR (khi acfg.ocr_fallback bật, mặc định bật)."""
    if not events:
        return resegment(words, acfg)
    events = sorted(events, key=lambda e: e["start"])
    groups: list[tuple[int | None, list[tuple]]] = []
    for w in words:
        ev = _event_of((w[0] + w[1]) / 2, events)
        if groups and groups[-1][0] == ev:
            groups[-1][1].append(w)
        else:
            groups.append((ev, [w]))
    for _ in range(2):
        _refine(groups, events)
    groups = [g for g in groups if g[1]]
    # OCR-first: từ nói trước/sau giờ phụ đề nhưng khớp chữ màn hình thì gắn vào câu đó
    # (vd. "还" nói trước khi "还真馋" hiện), để câu thành đầy đủ ngay từ đầu.
    groups = _rescue_orphans(groups, events)
    # Sự kiện sub nào Whisper đã nghe được phần lớn: chữ Whisper gán cho câu đó giống
    # chữ trên màn hình (>= 0,6) thì không bù, để khỏi đọc trùng câu đó hai lần.
    heard: dict[int, str] = {}
    for ev, ws in groups:
        if ev is not None and ws:
            heard[ev] = heard.get(ev, "") + "".join(w[2] for w in ws)
    covered = {i for i, t in heard.items() if _sim(t, events[i]["text"]) >= 0.6}
    out: list[Segment] = []
    dropped = 0
    merged = 0
    max_chars = int(acfg.max_chars)
    for ev, ws in groups:
        if ev is None:
            out += resegment(ws, acfg)          # lời thoại không có phụ đề đi kèm
            continue
        screen = events[ev]["text"]
        core = _norm(screen)
        st_ev, en_ev = float(events[ev]["start"]), float(events[ev]["end"])
        runs = _split_gaps(ws)                  # chữ cách nhau >= 1 giây không cùng một lượt lời
        kept = []
        for run in runs:
            # Mảnh chữ vụn bị _refine xếp nhầm sang câu khác (vd. "这是" lúc 13.32s của câu
            # "这这是啥东西" lúc 23.36s): ngắn, ít chữ, và nằm xa ngoài giờ sub -> bỏ luôn,
            # để khỏi lồng tiếng một chữ nghe nhầm trong lúc im lặng. Câu thật (vd. "不给"
            # 1.36-1.70) nằm trong giờ sub của nó nên không bị bỏ.
            mid = (run[0][0] + run[-1][1]) / 2
            if (run[-1][1] - run[0][0] < 0.5
                    and len(_norm("".join(w[2] for w in run))) <= 2
                    and (mid < st_ev - 2.0 or mid > en_ev + 2.0)):
                dropped += 1
                continue
            kept.append(run)
        # Một câu bị tách thành nhiều mảnh bởi khoảng lặng dài (người nói ngừng giữa
        # chừng, vd. "干" ... "肉" của "干肉", "老" ... "虎" của "老虎"): mỗi mảnh lại
        # được dịch thành cả câu đầy đủ nên lồng tiếng đọc trùng câu đó hai lần.
        # -> gộp các mảnh lại thành một câu khi ghép lại đúng bằng chữ trên màn hình.
        # Gộp ngay tại đây (trước khi bù OCR) khi mỗi mảnh đều ngắn (<= 2 chữ) và cả
        # câu không trải quá dài (<= max_duration): mảnh ngắn mà để riêng thì dịch hay
        # bị mở rộng thành cả câu, nên ưu tiên gộp hơn là để chỗ cho câu bù chen vào.
        # (Các mảnh dài hơn được gộp ở bước sau, sau khi đã bù OCR.)
        if len(kept) >= 2:
            joined = "".join("".join(w[2] for w in run) for run in kept)
            span = kept[-1][-1][1] - kept[0][0][0]
            if (_norm(joined) == _norm(screen) and len(_norm(joined)) <= max_chars * 1.6
                    and all(len(_norm("".join(w[2] for w in run))) <= 2 for run in kept)
                    and span <= float(getattr(acfg, "max_duration", 6.0))):
                kept = [[w for run in kept for w in run]]
                merged += 1
        # OCR-first: chữ của câu lấy từ màn hình, giờ lấy từ lời nói. Khớp từng chữ
        # của nhóm với chữ màn hình rồi chia chữ màn hình cho các cụm: chữ nghe sót
        # ở đầu/cuối câu thuộc về cụm đầu/cuối, chữ sót giữa hai cụm thuộc về cụm
        # trước. Nhờ vậy "死了。" thành "吵死了", "真馋" thành "还真馋" — chữ đúng như
        # nhà làm phim viết, giờ vẫn là giờ nói thật. Chỉ lấy chữ màn hình khi phần
        # lớn chữ của cụm đã khớp (>= 50%); cụm nghe nhầm hẳn thì giữ nguyên chữ
        # nghe được để bước bù OCR còn xóa đúng nó (vd. "老,是老。" của "狼是狼").
        spans = _core_spans(core, [_norm(w[2]) for w in ws])
        span_of = {id(w): sp for w, sp in zip(ws, spans)}
        run_info: list[tuple[list[tuple], int | None, int | None, bool]] = []
        for run in kept:
            hit = [span_of[id(w)] for w in run if span_of[id(w)][0] is not None]
            total = sum(len(_norm(w[2])) for w in run)
            matched = sum(span_of[id(w)][2] for w in run)
            if hit and total > 0 and matched * 2 >= total:
                run_info.append((run, min(c[0] for c in hit), max(c[1] for c in hit), True))
            else:
                run_info.append((run, None, None, False))
        use_idx = [i for i, (_, _, _, u) in enumerate(run_info) if u]
        for k, i in enumerate(use_idx):
            run, c0, c1, _ = run_info[i]
            if k == 0:
                c0 = 0
            if k == len(use_idx) - 1:
                c1 = len(core)
            elif k + 1 < len(use_idx):
                c1 = run_info[use_idx[k + 1]][1]
            run_info[i] = (run, c0, c1, True)
        # Chữ nói thêm sau khi phụ đề đã tắt (vd. "水" của "有有一点水", "和" của
        # "修修能用"): từ đó không có trong chữ màn hình nhưng nói thật, và nói quá
        # giờ phụ đề nên không phải nghe nhầm chữ màn hình -> giữ lại, nối vào cuối
        # câu cuối cùng của sự kiện. Từ nghe nhầm trong giờ phụ đề (vd. "拽" của
        # "寨") thì không nối, vì chữ màn hình đã có sẵn trong câu.
        last_run = run_info[use_idx[-1]][0] if use_idx else None
        extra = ""
        if last_run is not None:
            hit_idx = [j for j, w in enumerate(last_run) if span_of[id(w)][0] is not None]
            if hit_idx:
                last_hit = max(hit_idx)
                extra = "".join(
                    w[2] for w in last_run[last_hit + 1:]
                    if span_of[id(w)][0] is None and w[1] > en_ev
                )
        # Chữ nói thêm trước khi phụ đề hiện (vd. "我们抢小队" trước "他们抢大队"):
        # cả một cụm nói thật nhưng phụ đề chỉ hiện nửa sau -> giữ lại, nối vào đầu
        # câu đầu tiên. Chỉ nối khi cụm đủ dài (>= 2 chữ) và nói trước giờ phụ đề,
        # để khỏi nối nhầm một chữ nghe nhầm chữ đầu màn hình (vd. "拽" của "寨"
        # chỉ có một chữ). Cụm nói lắp như "有井" trước "井真有井" cũng được giữ
        # (đúng lời nói thật, như bản cũ) — thà giữ lời vấp còn hơn mất một vế câu.
        first_run = run_info[use_idx[0]][0] if use_idx else None
        prefix = ""
        if first_run is not None:
            hit_idx = [j for j, w in enumerate(first_run) if span_of[id(w)][0] is not None]
            if hit_idx:
                first_hit = min(hit_idx)
                lead = first_run[:first_hit]
                if (lead and lead[0][0] < st_ev
                        and sum(len(_norm(w[2])) for w in lead) >= 2
                        and all(span_of[id(w)][0] is None for w in lead)):
                    prefix = "".join(w[2] for w in lead)
        for run, c0, c1, use_screen in run_info:
            if use_screen:
                text = _screen_span_text(screen, len(core), c0, c1)
                if not text or not any(ch.isalnum() for ch in text):
                    text = " ".join("".join(w[2] for w in run).split()).strip(" ，,、")
                else:
                    if run is first_run and prefix:
                        text = prefix + text
                    if run is last_run and extra:
                        text += extra
            else:
                text = " ".join("".join(w[2] for w in run).split()).strip(" ，,、")
            if not any(ch.isalnum() for ch in text):
                continue
            if len(text) > max_chars * 1.6:       # phụ đề đứng yên quá lâu -> chia nhỏ, cùng giữ chữ trên màn hình
                subs = resegment(run, acfg)
                for s in subs:
                    s.ocr = screen
                    # Câu dài chia nhỏ: mỗi mảnh lấy đoạn chữ màn hình theo từ của nó.
                    sub = [w for w in run if s.start - 0.01 <= w[0] and w[1] <= s.end + 0.01]
                    hit = [span_of[id(w)] for w in sub if span_of[id(w)][0] is not None]
                    tot = sum(len(_norm(w[2])) for w in sub)
                    mat = sum(span_of[id(w)][2] for w in sub)
                    if hit and tot > 0 and mat * 2 >= tot:
                        t2 = _screen_span_text(screen, len(core), min(c[0] for c in hit), max(c[1] for c in hit))
                        if t2 and any(ch.isalnum() for ch in t2):
                            s.text = t2
                if run is first_run and prefix and subs:
                    subs[0].text = prefix + subs[0].text
                if run is last_run and extra and subs:
                    subs[-1].text += extra
                out.extend(subs)
                continue
            out.append(Segment(id=0, start=round(run[0][0], 3), end=round(run[-1][1], 3), text=text, ocr=screen))
    out.sort(key=lambda s: s.start)
    if dropped:
        log("asr", f"Bỏ {dropped} mảnh chữ vụn nghe nhầm (xa giờ sub)")
    if getattr(acfg, "ocr_fallback", True):
        n, n_removed = _ocr_fallback(out, events, acfg, covered)
        if n_removed:
            log("asr", f"Xóa {n_removed} mảnh nghe nhầm, thay bằng chữ trên màn hình")
        if n:
            log("asr", f"Bù {n} câu từ phụ đề gốc (ASR không nghe được)")
            out.sort(key=lambda s: s.start)
    merged += _merge_screen_fragments(out, acfg)
    if merged:
        log("asr", f"Gộp {merged} câu bị tách thành nhiều mảnh (cùng một câu phụ đề)")
        out.sort(key=lambda s: s.start)
    for i, s in enumerate(out, 1):
        s.id = i
    return out
