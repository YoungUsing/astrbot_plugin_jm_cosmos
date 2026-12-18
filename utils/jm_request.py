"""只从当前消息解析 JM 工具请求，不接受模型提供的搜索词或下载目标。"""

import re
import unicodedata

TOOLS = {"jm_search", "jm_lookup", "jm_download"}
_PREFIX = r"(?:请|麻烦|能不能|可以)? *(?:帮我|给我|帮忙)? *"
_SITE = r"(?:(?:在|去|到|用|从|上) *)?(?:jm(?:comic)?|禁漫天堂|禁漫)(?: *(?:上面|上|里|中))? *"
_SEARCH = r"(?:搜索|搜搜|搜|查找|查查|查询|查)(?:一下|下|一搜)? *"
_DOWNLOAD = r"(?:下载|发我|发给我)(?:一下|下)? *"
_LABEL = r"(?:神秘小数字|神秘数字|车牌号?|本子|漫画|编号|id)"
_ID = rf"{_LABEL}? *[:#]? *([0-9]{{1,10}})"


def parse_request(text: str) -> tuple[str, str] | None:
    text = unicodedata.normalize("NFKC", text).strip().rstrip("。!?").strip()
    if not text or len(text) > 256 or len(text.splitlines()) != 1:
        return None
    text = " ".join(text.split())
    if re.search(
        r"验证码|动态码|密码|订单号|手机号|不要|禁止|别搜|别查|别下|不用|不想|取消",
        text,
    ):
        return None
    if re.fullmatch(r"[0-9]{6}", text):
        return "jm_lookup", text

    download = re.fullmatch(
        rf"{_PREFIX}(?:{_SITE}{_DOWNLOAD}|{_DOWNLOAD}{_SITE}|"
        rf"{_DOWNLOAD}(?=神秘|车牌|[0-9]{{6}}$)){_ID} *(?:吧|谢谢)?",
        text,
        re.I,
    )
    if download:
        return "jm_download", download[1]
    lookup = re.fullmatch(
        rf"{_PREFIX}(?:{_SEARCH}|看看 *)?(?:{_SITE}|(?=神秘|车牌)){_ID}"
        r" *(?:的)?(?:详情|是什么|是啥|信息)?",
        text,
        re.I,
    )
    if lookup:
        return "jm_lookup", lookup[1]

    # 站点和搜索动作必须同时出现于请求开头，避免引用、闲聊或泛搜索触发。
    search = re.match(
        rf"{_PREFIX}(?:{_SITE}{_SEARCH}|{_SEARCH}(?:jm|禁漫天堂) *上(?:面)?的?) *:? *",
        text,
        re.I,
    )
    if search:
        term = text[search.end() :].strip()
        if not term or re.match(
            r"怎么|如何|功能|工具|命令|教程|引擎|是什么|不到|不了|失败|不能|结果|记录|历史|接口|报错|异常|速度|过|不出|有问题",
            term,
        ):
            return None
        if re.fullmatch(r"[0-9]{1,10}", term):
            return "jm_lookup", term
        return "jm_search", term
    return None
