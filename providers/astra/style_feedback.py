"""Local, opt-in player feedback for Astra's narrative DELIVERY, never lore.

This is prompt adaptation, NOT training neural model weights. Only a fixed
style vocabulary is stored: no free-text feedback, NPC secret, scene source,
or player message is sent into the shared Astra context from this channel.
Immutable feedback applies to FUTURE requests; the already queued scene
keeps the original source+prompt identity.
"""
from __future__ import annotations

from pathlib import Path
import re

from core.turns import digest

_TAGS={
    "too_bookish":("avoid","Не пересказывай случившееся отвлечённым книжным голосом: показывай сцену изнутри."),
    "empty_phrases":("avoid","Убирай штампованные метафоры, абстрактные эпитеты и бессодержательные повторы."),
    "forced_drama":("avoid","Не создавай неожиданные угрозы, интриги или смерть без подтверждённых действий мира."),
    "flat_npcs":("avoid","Различай персонажей только по подтверждённым репликам и поступкам, без общей манеры речи."),
    "excessive_praise":("avoid","Не заставляй персонажей беспричинно восхищаться Эдом, даже после крупных событий."),
    "slow_pacing":("avoid","Не затягивай вступление к уже произошедшему событию."),
    "agency_violation":("avoid","Остановись до следующего решения Эда; не объясняй его планы и чувства как факты."),
    "weak_consequences":("avoid","Сосредоточься на уже подтверждённых последствиях и цене выбора."),
    "good_dialogue":("prefer","Сохраняй живую, различимую речь NPC без правки исходных реплик."),
    "earned_tension":("prefer","Подчёркивай цену подтверждённых препятствий без искусственного поворота сюжета."),
    "natural_rhythm":("prefer","Чередуй спокойные и напряжённые моменты в соответствии с исходными событиями."),
    "immersive_presence":("prefer","Передавай ощущение участия Эда через доступные ему детали и действия."),
    "meaningful_aftermath":("prefer","Возвращайся к последствиям прошлых наблюдавшихся событий, но не закрывай их самовольно."),
}
_ID=re.compile(r"as-scene-[a-f0-9]{48}\Z")
_SHA=re.compile(r"[a-f0-9]{64}\Z")
_MAX_EVENTS=256


def tags():
    return dict(_TAGS)


def _check(event):
    if (not isinstance(event,dict)
        or set(event)!={"schema","scope","request","pair_sha256","rating","tags","sha256"}
        or event["schema"]!=1 or event["scope"]!="synthetic"
        or not isinstance(event["request"],str)
        or not _ID.fullmatch(event["request"])
        or not isinstance(event["pair_sha256"],str)
        or not _SHA.fullmatch(event["pair_sha256"])
        or type(event["rating"]) is not int or not 1<=event["rating"]<=5
        or not isinstance(event["tags"],list)
        or not 1<=len(event["tags"])<=4
        or len(set(event["tags"]))!=len(event["tags"])
        or any(t not in _TAGS for t in event["tags"])
        or digest({k:v for k,v in event.items() if k!="sha256"})!=event["sha256"]):
        raise ValueError("Invalid source-bound Astra style feedback")
    # Positive labels only praise genuine strengths; negative labels
    # describe corrections. Do not mix opposite polarities in one rating.
    mood="prefer" if event["rating"]>=4 else "avoid" if event["rating"]<=2 else None
    if mood is None or any(_TAGS[t][0]!=mood for t in event["tags"]):
        raise ValueError("Feedback rating and style tags disagree")
    return event


def feedback(*,request,pair_sha256,rating,chosen):
    packet={"schema":1,"scope":"synthetic","request":request,
            "pair_sha256":pair_sha256,"rating":rating,
            "tags":sorted(chosen) if isinstance(chosen,(list,tuple)) else chosen}
    envelope={**packet,"sha256":digest(packet)}
    return _check(envelope)


def aggregate(root):
    """Bounded ratings of source-bound drafts; positive ratings need approval."""
    from core import native_session_store as store
    root=store._safe_root(root)
    directory=root/"astra"
    if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
        raise ValueError("Astra feedback must reside in local private session directory")
    if not directory.exists():
        return None
    files=sorted(directory.glob("as-scene-*.feedback.json"))
    if len(files)>_MAX_EVENTS:
        raise ValueError("Too many Astra feedback records; archive explicitly")
    if not files:
        return None
    votes=[]
    for file in files:
        event=_check(store._read(file))
        if file.name!=event["request"]+".feedback.json":
            raise ValueError("Astra feedback filename does not match request")
        votes.append(event["tags"])
    return profile_from_votes(votes)


def profile_from_votes(votes):
    """Same fixed vocabulary for the native session and local website."""
    if not votes:return None
    if len(votes)>_MAX_EVENTS:raise ValueError("Too many Astra feedback records")
    counts={}
    for chosen in votes:
        if (not isinstance(chosen,list) or not 1<=len(chosen)<=4
            or len(set(chosen))!=len(chosen) or any(t not in _TAGS for t in chosen)):
            raise ValueError("Invalid fixed style feedback")
        for t in chosen:counts[t]=counts.get(t,0)+1
    result={"schema":1,"count":len(votes)}
    for mood in ("avoid","prefer"):
        ranked=sorted(((-count,tag) for tag,count in counts.items()
                       if _TAGS[tag][0]==mood))[:4]
        result[mood]=[{"tag":tag,"votes":-negative,
                       "guidance":_TAGS[tag][1]} for negative,tag in ranked]
    return result


def validated_profile(value):
    """Disallow arbitrary prompt injections disguised as feedback."""
    if value is None:
        return None
    if (not isinstance(value,dict) or set(value)!={"schema","count","avoid","prefer"}
        or value["schema"]!=1
        or type(value["count"]) is not int or not 1<=value["count"]<=_MAX_EVENTS):
        raise ValueError("Invalid Astra style profile")
    for mode in ("avoid","prefer"):
        group=value[mode]
        if (not isinstance(group,list) or len(group)>4
            or len({x.get("tag") for x in group if isinstance(x,dict)})!=len(group)):
            raise ValueError("Invalid Astra style feedback group")
        for item in group:
            if (not isinstance(item,dict)
                or set(item)!={"tag","votes","guidance"}
                or item["tag"] not in _TAGS or _TAGS[item["tag"]][0]!=mode
                or item["guidance"]!=_TAGS[item["tag"]][1]
                or type(item["votes"]) is not int
                or not 1<=item["votes"]<=value["count"]):
                raise ValueError("Unsafe Astra style feedback instruction")
    return value
