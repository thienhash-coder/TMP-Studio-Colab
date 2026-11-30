"""Ghép nhận dạng giọng nói (thời gian từng từ) với phụ đề gốc đọc bằng OCR.

Phụ đề in sẵn do người làm video tự gõ -> ranh giới câu chuẩn (thường mỗi câu = một lượt lời của một
người) và chữ chính xác hơn ASR. Mỗi từ ASR được gán vào câu phụ đề đang hiện lúc từ đó được nói;
các từ không có phụ đề đi kèm thì ngắt câu như bình thường.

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
        # thì bỏ qua cả dãy. Mỗi vòng hoặc giảm số câu hoặc tiến i lên nên dừng.
        i = i if done else j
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
        for run in kept:
            text = " ".join("".join(w[2] for w in run).split()).strip(" ，,、")
            if not any(ch.isalnum() for ch in text):
                continue
            if len(text) > max_chars * 1.6:       # phụ đề đứng yên quá lâu -> chia nhỏ, cùng giữ chữ trên màn hình
                for s in resegment(run, acfg):
                    s.ocr = screen
                    out.append(s)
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
