import os
import re
import zipfile
from pathlib import Path

LANGS = [
    ("中文", "zh"),
    ("繁体中文", "zht"),
    ("英语", "en"),
    ("日语", "ja"),
    ("韩语", "ko"),
    ("法语", "fr"),
    ("德语", "de"),
    ("西班牙语", "es"),
    ("葡萄牙语", "pt"),
    ("俄语", "ru"),
    ("意大利语", "it"),
    ("阿拉伯语", "ar"),
    ("泰语", "th"),
    ("越南语", "vi"),
    ("印尼语", "id"),
    ("荷兰语", "nl"),
    ("波兰语", "pl"),
    ("土耳其语", "tr"),
    ("印地语", "hi"),
    ("乌克兰语", "uk"),
]

LANG_NAME = dict((c, n) for n, c in LANGS)

NLLB_LANG = {
    "zh": "zho_Hans",
    "zht": "zho_Hant",
    "en": "eng_Latn",
    "ja": "jpn_Jpan",
    "ko": "kor_Hang",
    "fr": "fra_Latn",
    "de": "deu_Latn",
    "es": "spa_Latn",
    "pt": "por_Latn",
    "ru": "rus_Cyrl",
    "it": "ita_Latn",
    "ar": "arb_Arab",
    "th": "tha_Thai",
    "vi": "vie_Latn",
    "id": "ind_Latn",
    "nl": "nld_Latn",
    "pl": "pol_Latn",
    "tr": "tur_Latn",
    "hi": "hin_Deva",
    "uk": "ukr_Cyrl",
}

OPUS_KEY = {"zh": "en-zh", "en": "zh-en"}
PAIR_ONLY = set(OPUS_KEY)

_LOADED = {}


class TranslateError(Exception):
    pass


def model_roots():
    from ..config import CFG, project_root

    roots = []
    env = os.environ.get("PD2Q_MODELS")
    if env:
        roots.append(Path(env))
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
    if _nllb_dir() is not None:
        return True
    if _pair_for("en", to) is not None:
        return True
    if _pair_for("zh", to) is not None:
        return True
    return False


def all_langs():
    return list(LANGS)


def _ensure_pair(key):
    for r in model_roots():
        base = r / "_pair" / key
        got = _find_pair_dir(base)
        if got is not None:
            return got
    for r in model_roots():
        pkg = r / ("translate-%s-1_9.argosmodel" % key.replace("-", "_"))
        if not pkg.exists():
            pkg = r / ("translate-%s-1_9.argosmodel" % key)
        if not pkg.exists():
            continue
        base = r / "_pair" / key
        try:
            base.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(str(pkg)) as zf:
                zf.extractall(str(base))
        except Exception:
            continue
        got = _find_pair_dir(base)
        if got is not None:
            return got
    return None


def _find_pair_dir(base):
    if not base.exists():
        return None
    if (base / "model" / "model.bin").exists() and (base / "sentencepiece.model").exists():
        return base
    for sub in base.iterdir():
        if not sub.is_dir():
            continue
        if (sub / "model" / "model.bin").exists() and (sub / "sentencepiece.model").exists():
            return sub
    return None


def _pair_for(src, to):
    key = None
    if src == "en" and to == "zh":
        key = "en-zh"
    elif src == "zh" and to == "en":
        key = "zh-en"
    if key is None:
        return None
    return _ensure_pair(key)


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
    kana = 0
    hangul = 0
    cyr = 0
    arab = 0
    thai = 0
    deva = 0
    for ch in text:
        o = ord(ch)
        if 0x3040 <= o <= 0x30FF:
            kana += 1
        elif 0xAC00 <= o <= 0xD7AF or 0x1100 <= o <= 0x11FF:
            hangul += 1
        elif 0x0400 <= o <= 0x04FF:
            cyr += 1
        elif 0x0600 <= o <= 0x06FF or 0x0750 <= o <= 0x077F:
            arab += 1
        elif 0x0E00 <= o <= 0x0E7F:
            thai += 1
        elif 0x0900 <= o <= 0x097F:
            deva += 1
        elif 0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF:
            cjk += 1
        elif ch.isascii() and ch.isalpha():
            latin += 1
    counts = [
        ("ja", kana),
        ("ko", hangul),
        ("ru", cyr),
        ("ar", arab),
        ("th", thai),
        ("hi", deva),
        ("zh", cjk),
        ("en", latin),
    ]
    counts.sort(key=lambda x: -x[1])
    if counts[0][1] == 0:
        return None
    if counts[0][0] == "ja" and counts[0][1] >= 2:
        return "ja"
    if counts[0][0] == "zh":
        return "zh"
    return counts[0][0]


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


def translate(text, to="zh", src=None, **_):
    text = (text or "").strip()
    if not text:
        return ""
    nd = _nllb_dir()
    src_lang = src or _detect(text) or "en"
    if src_lang == to or (src_lang == "zh" and to == "zht"):
        return text
    pair = _pair_for(src_lang, to)
    if pair is None and nd is None:
        raise TranslateError("找不到离线翻译模型，请把 models 文件夹放到软件同目录")
    lines = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            lines.append("")
            continue
        sents = _split(line)
        try:
            if pair is not None:
                sp, tr = _engine("pair-" + str(pair), pair)
                seg = _run_opus(sp, tr, sents)
            elif nd is not None:
                s = NLLB_LANG.get(src_lang, "eng_Latn")
                t = NLLB_LANG.get(to, "zho_Hans")
                sp, tr = _engine("nllb", nd)
                seg = _run_nllb(sp, tr, sents, s, t)
            else:
                od = _opus_dir(OPUS_KEY.get(to) or "en-zh")
                if od is None:
                    raise TranslateError("当前模型不支持这个语言方向")
                sp, tr = _engine("opus-" + OPUS_KEY.get(to, "en-zh"), od)
                seg = _run_opus(sp, tr, sents)
        except TranslateError:
            raise
        except Exception as e:
            raise TranslateError("离线翻译失败：%s" % e)
        out = "".join(seg) if to in ("zh", "zht") else " ".join(x for x in seg if x).strip()
        lines.append(_tidy(out, to))
    return "\n".join(lines).strip()


def _tidy(t, to):
    t = (t or "").replace("\ufffd", "")
    t = t.replace("\u2047", "").replace("\u2049", "")
    t = re.sub(r"\s+", " ", t).strip()
    if to in ("zh", "zht"):
        t = re.sub(r" ?([,.;:!?])", r"\1", t)
        t = t.replace(",", "，").replace(";", "；").replace(":", "：")
        t = t.replace("!", "！").replace("?", "？")
        t = re.sub(r"\.(?=\s|$)", "。", t)
        t = re.sub(r"(?<=[\u4e00-\u9fff]) (?=[\u4e00-\u9fff])", "", t)
        t = re.sub(r" ?([,.;:!?])", r"\1", t)
        t = re.sub(r"([\u4e00-\u9fff]) (?=[0-9])", r"\1", t)
        t = re.sub(r"([0-9]) (?=[\u4e00-\u9fff])", r"\1", t)
        t = re.sub(r"([0-9]) (?=[0-9])", r"\1", t)
        t = re.sub(r"\s*([，。；：！？])\s*", r"\1", t)
    return t


def translate_lines(lines, to="zh", src=None):
    out = []
    for line in lines:
        t = (line or "").strip()
        if not t:
            out.append("")
            continue
        out.append(translate(t, to, src=src))
    return out
