import re
from pathlib import Path

LANGS = [
    ("中文", "zh"),
    ("英语", "en"),
]

NLLB_LANG = {"zh": "zho_Hans", "en": "eng_Latn"}
OPUS_KEY = {"zh": "en-zh", "en": "zh-en"}

_LOADED = {}


class TranslateError(Exception):
    pass


def model_roots():
    from ..config import CFG, project_root

    roots = []
    p = CFG.get("models_dir")
    if p:
        roots.append(Path(p))
    roots.append(project_root() / "models")
    roots.append(Path(__file__).resolve().parents[2] / "models")
    return roots


def _nllb_dir():
    for r in model_roots():
        d = r / "nllb"
        if (d / "model.bin").exists():
            return d
    return None


def _opus_dir(key):
    for r in model_roots():
        d = r / key
        if (d / "model" / "model.bin").exists():
            return d
    return None


def has_model(to="zh"):
    return _nllb_dir() is not None or _opus_dir(OPUS_KEY.get(to, "en-zh")) is not None


def _engine(kind, d):
    if kind in _LOADED:
        return _LOADED[kind]
    import ctranslate2
    import sentencepiece as spm

    if kind == "nllb":
        sp = spm.SentencePieceProcessor(model_file=str(d / "sentencepiece.bpe.model"))
        tr = ctranslate2.Translator(str(d), device="cpu", compute_type="int8")
    else:
        sp = spm.SentencePieceProcessor(model_file=str(d / "sentencepiece.model"))
        tr = ctranslate2.Translator(str(d / "model"), device="cpu", compute_type="int8")
    _LOADED[kind] = (sp, tr)
    return _LOADED[kind]


def _detect(text):
    cjk = 0
    latin = 0
    for ch in text:
        if "\u4e00" <= ch <= "\u9fff":
            cjk += 1
        elif ch.isascii() and ch.isalpha():
            latin += 1
    if cjk == 0 and latin == 0:
        return None
    return "zh" if cjk * 2 >= latin else "en"


def _split(line, limit=180):
    parts = [x for x in re.split(r"(?<=[。！？；!?;：:])", line) if x.strip()]
    out = []
    for p in parts:
        p = p.strip()
        while len(p) > limit:
            cut = p.rfind(" ", 0, limit)
            if cut < limit // 2:
                cut = limit
            out.append(p[:cut].strip())
            p = p[cut:].strip()
        if p:
            out.append(p)
    return out or [line]


def _run_nllb(sp, tr, sents, src, tgt):
    batch = [[src] + sp.encode(s, out_type=str) + ["</s>"] for s in sents]
    res = tr.translate_batch(
        batch,
        target_prefix=[[tgt]] * len(batch),
        beam_size=3,
        end_token="</s>",
        max_decoding_length=200,
    )
    out = []
    for r in res:
        h = r.hypotheses[0]
        if h and h[0] == tgt:
            h = h[1:]
        out.append(sp.decode(h).strip())
    return out


def _run_opus(sp, tr, sents):
    pieces = [sp.encode(s, out_type=str) for s in sents]
    res = tr.translate_batch(pieces, beam_size=4, max_batch_size=16)
    out = []
    for r in res:
        out.append("".join(r.hypotheses[0]).replace("\u2581", " ").strip())
    return out


def translate(text, to="zh", **_):
    text = (text or "").strip()
    if not text:
        return ""
    nd = _nllb_dir()
    od = None if nd else _opus_dir(OPUS_KEY.get(to) or "en-zh")
    if nd is None and od is None:
        raise TranslateError("找不到离线翻译模型，请把 models 文件夹放到软件同目录")
    src_lang = _detect(text)
    if nd is not None and src_lang == to:
        return text
    lines = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            lines.append("")
            continue
        sents = _split(line)
        try:
            if nd is not None:
                src = NLLB_LANG.get(src_lang or "en", "eng_Latn")
                tgt = NLLB_LANG.get(to, "zho_Hans")
                sp, tr = _engine("nllb", nd)
                seg = _run_nllb(sp, tr, sents, src, tgt)
            else:
                sp, tr = _engine("opus-" + OPUS_KEY.get(to, "en-zh"), od)
                seg = _run_opus(sp, tr, sents)
        except TranslateError:
            raise
        except Exception as e:
            raise TranslateError("离线翻译失败：%s" % e)
        lines.append("".join(seg) if to == "zh" else " ".join(x for x in seg if x).strip())
    return "\n".join(lines).strip()
