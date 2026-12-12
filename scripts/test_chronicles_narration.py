"""First visible Astra scene draft from a recovered native encounter.

Narration qualification only. No NPC secrets, model-driven native actions,
inventory assumptions, source mutation or canonical publication.
"""
import argparse
import json
from pathlib import Path
from core.turns import digest
from providers.astra.client import AstraClient,ProviderPending
from scripts.native_turn import write_new
from integrations.canon_migration_perception import checked_public_text

def prompt_from_preview(preview,player_source,action,visible_context=None):
    p=preview["plan"]["packet"]
    b=preview["encounter_binding"]["packet"]
    s=player_source["packet"]
    if (preview.get("status")!="private_structural_preview" or digest(p)!=preview["plan"]["hash"]
        or digest(b)!=preview["encounter_binding"]["hash"] or digest(s)!=player_source["hash"]
        or p["capture"]!=s["capture"] or p["boundary"]!=s["boundary"]
        or b["plan"]!=preview["plan"]["hash"]):
        raise ValueError("Expected the matching recovered scene")
    if not isinstance(action,str) or not action.strip() or len(action)>4000:
        raise ValueError("Enter Ed's next words or voluntary intent")
    # Explicitly build only player-visible data. Never serialize the plan,
    # roster traits, memories, source archive or private combat state.
    visible={"точка_продолжения":p["boundary"]["endpoint"],
        "дата":s["calendar_label"],
        "состояние_героя":s["condition"].get("injuries",""),
        "присутствующие":[{"видимое_имя":r["public_label"],"присутствие":r["access"],
            "понимание_речи":r["comprehension"]} for r in b["review"]["packet"]["actors"]
            if r["access"] in ("same_room","adjacent_visible")],
        "намерение_Эда":action}
    if visible_context is not None:
        if (not isinstance(visible_context,dict) or set(visible_context)!={"source_scene","source_id","visible_canon"}
            or visible_context["source_scene"]!=p["boundary"]["source_scene"]
            or visible_context["source_id"]!=p["boundary"]["source_id"]
            or not isinstance(visible_context["visible_canon"],str)
            or not 1<=len(visible_context["visible_canon"])<=24000):
            raise ValueError("Visible context must belong to this exact scene")
        visible["проверенный_видимый_канон"]=visible_context["visible_canon"]
    return """Продолжи интерактивную сцену Хроник Эдварда с указанного момента. Ты невидимый рассказчик. Игрок управляет добровольными решениями и словами Эда. Все остальные персонажи самостоятельны. Пиши по-русски, живой сценой, с отдельными абзацами для реплик и действий. Не повторяй анкету персонажей, не перечисляй варианты действий. Сохраняй пол, природу, размеры, положение в пространстве и доступные языки каждого участника. Передавай чужую непонятную речь через установленный канал перевода. Не додумывай неизвестные внутренние мотивы как факты. Показывай конкретное действие, а не украшай каждую фразу сравнением. Если Эд потерял сознание, не приписывай ему наблюдения, мысли, ощущения или решения; при необходимости явно отдели краткий внешний кадр действий окружающих от восприятия героя. Дай персонажам реагировать естественно, с разными мнениями и эмоциями. Учитывай травмы Эда, не исцеляй его и не придумывай неизвестный инвентарь, новые силы или результаты боя. Не раскрывай неизвестные имена и тайны. Не выдавай собственные догадки о прошлом за канон. Ирса переводит; Вельдора не говорит человеческим голосом. Не отвечай за Эда, не перескакивай через существенные решения. Это черновик одной сцены, без изменения сохранения. Выведи только повествование, без отчёта, JSON и пояснений.
""" + json.dumps(visible,ensure_ascii=False)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview",type=Path,required=True)
    parser.add_argument("--player-source",type=Path,required=True)
    parser.add_argument("--visible-context",type=Path,help="Explicitly reviewed player-visible scene context, no private NPC material")
    parser.add_argument("--bridge",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--allow-shared-narrator",action="store_true")
    parser.add_argument("--timeout",type=int,default=200)
    a=parser.parse_args()
    if not a.allow_shared_narrator:parser.error("Explicit visible-context opt-in required")
    if not 1<=a.timeout<=600:parser.error("Invalid timeout")
    root=Path(__file__).resolve().parents[1]
    if a.out.resolve().is_relative_to(root) or a.out.exists():parser.error("Use a new private draft path outside checkout")
    preview=json.loads(a.preview.read_text(encoding="utf-8-sig"))
    player=json.loads(a.player_source.read_text(encoding="utf-8-sig"))
    client=AstraClient(a.bridge,allow_shared_narrator=True)
    health=client.bridge_health()
    print("Astra bridge:",health["status"],flush=True)
    if health["status"]!="connected":raise SystemExit("Open Astra and activate the existing bridge plugin.")
    action=input("Эд: ")
    context=json.loads(a.visible_context.read_text(encoding="utf-8-sig")) if a.visible_context else None
    prompt=prompt_from_preview(preview,player,action,context)
    ident="resume294-"+digest([preview["plan"]["hash"],prompt])[:40]
    print("Astra request:",ident,flush=True)
    client.submit(ident,prompt,scope="story-visible")
    try:
        prose=client.result(ident,timeout=a.timeout)["text"]
    except ProviderPending:
        raise SystemExit("Draft pending. Run the same command with exactly the same input to recover the existing request.")
    checked_public_text(preview["encounter_binding"]["packet"]["review"],prose)
    write_new(a.out,{"status":"visible_narration_draft","request":ident,"source_scene":preview["plan"]["packet"]["boundary"]["source_scene"],
        "action":action,"prose":prose,"native_state_changed":False,"canonical_activation_allowed":False})
    print("\n"+prose)

if __name__=="__main__":
    main()
