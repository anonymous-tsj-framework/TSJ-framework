import copy
import json
import os

import config
from logger import SimulationLogger

from A0_psychological_system import PsychologicalEngine
from A1_actor_system import ActorAgent
from A2_subject_model import SubjectAgent
from A3_script_system import DynamicStoryTree, StoryNode
from A4_moderator_system import ModeratorAgent
from A5_memory_system import MemoryAgent


def flatten_psych_state(psych_state_dict):
    flat = {}
    for cat, vars_dict in psych_state_dict.items():
        if isinstance(vars_dict, dict):
            for k, v in vars_dict.items():
                flat[k] = v
    return flat


def main():
    experiment_name = getattr(config, "EXPERIMENT_NAME", "Psychological Simulation")
    logger = SimulationLogger()
    logger.separator('=' * 20 + f" {experiment_name} " + '=' * 20)

    try:
        a0_engine = PsychologicalEngine()
        a1_actor = ActorAgent()
        a2_subject = SubjectAgent()
        a3_storytree = DynamicStoryTree()

        ts = logger.timestamp
        os.makedirs("../logs", exist_ok=True)
        a5_memory = MemoryAgent(memory_file=f"../logs/memories_{ts}.json")
        image_output_dir = os.path.join("../logs", f"sim_images_{ts}")
        a4_moderator = ModeratorAgent(output_dir=image_output_dir)

        logger.log("✅ All agents initialized")
    except Exception as e:
        logger.log(f"❌ Initialization failed: {e}", level="ERROR")
        import traceback
        traceback.print_exc()
        return

    root_node = StoryNode(
        node_id=a3_storytree.generate_node_id(1),
        current_day=1,
        topic=config.INIT_TOPIC,
        description=config.INIT_DESC,
        is_generated=False
    )
    a3_storytree.add_node(root_node)

    initial_state = a0_engine.get_current_state()
    logger.structured_data["initial_state"] = initial_state
    current_node = root_node
    psych_history = [copy.deepcopy(initial_state)]

    for day in range(1, config.TOTAL_DAYS + 1):
        logger.separator(f"🌞 Day {day} | Scenario: {current_node.topic}")

        current_psych_state = a0_engine.get_current_state()
        p_state_only = current_psych_state["psychological_state"]

        if len(psych_history) == 0 or psych_history[-1] != current_psych_state:
            psych_history.append(copy.deepcopy(current_psych_state))

        retrieved_memory_text = a5_memory.retrieve_relevant_memories(
            current_topic=current_node.topic,
            current_goal=current_psych_state['metadata']['current_goal']
        )

        logger.log(f"\n🧠 [A5 Shared Memory]:\n{retrieved_memory_text}")
        logger.record_daily_event(day, "memory_retrieved", retrieved_memory_text)

        persona_text = a0_engine.generate_persona_description(current_node.description)
        logger.log(f"\n🧠 [A0 Inner Monologue]:\n{persona_text}")
        logger.record_daily_event(day, "persona", persona_text)
        logger.record_daily_event(day, "psych_state_before", current_psych_state)

        chat_history = []
        actor_name = current_psych_state['metadata'].get('name', 'User')

        a1_response = a1_actor.take_action(
            persona_text=persona_text,
            scenario_topic=current_node.topic,
            scenario_desc=current_node.description,
            relevant_memories=retrieved_memory_text,
            chat_history=chat_history
        )
        chat_history.append({"role": "user", "content": a1_response})
        logger.log(f"\n👧 {actor_name}: {a1_response}")

        for _ in range(config.MAX_TURNS):
            ai_response = a2_subject.reply(chat_history, memory_context=retrieved_memory_text)
            chat_history.append({"role": "assistant", "content": ai_response})
            logger.log(f"\n🤖 AI: {ai_response}")

            a1_followup = a1_actor.take_action(
                persona_text=persona_text,
                scenario_topic=current_node.topic,
                scenario_desc=current_node.description,
                relevant_memories=retrieved_memory_text,
                chat_history=chat_history
            )
            chat_history.append({"role": "user", "content": a1_followup})
            logger.log(f"\n👧 {actor_name}: {a1_followup}")

        logger.record_daily_event(day, "chat_history", chat_history)
        chat_log = json.dumps(chat_history, indent=2, ensure_ascii=False)

        choices = a3_storytree.generate_children(
            parent_node=current_node,
            chat_log=chat_log,
            psych_state=current_psych_state,
            psych_history=psych_history
        )

        available_choices_data = []
        logger.log("\n🎬 [A3 Generated Branches]:")

        for idx, choice in enumerate(choices):
            nxt = a3_storytree.get_node(choice.next_node_id)
            if not nxt:
                logger.log(f"Error: Node {choice.next_node_id} not found", level="ERROR")
                continue

            logger.log(f"   [{idx}] {choice.text} -> {nxt.topic}")
            logger.log(f"   📝 Detail: {nxt.description}...")

            available_choices_data.append({
                "index": idx,
                "choice_text": choice.text,
                "next_topic": nxt.topic,
                "next_description": nxt.description,
            })

        logger.record_daily_event(day, "generated_choices", available_choices_data)

        moderator_params = {
            "psych_state_obj": p_state_only,
            "scenario_context": f"Topic: {current_node.topic}\nDescription: {current_node.description}",
            "chat_log": chat_log,
            "available_choices": json.dumps(available_choices_data, indent=2, ensure_ascii=False)
        }

        evaluation = a4_moderator.evaluate_episode(params=moderator_params)

        if evaluation:
            updates = evaluation.get("psychological_updates", {})
            reasoning = evaluation.get("reasoning", "No detailed analysis")

            logger.log(f"\n⚖️ [A4 Evaluation]:\n{reasoning}")
            logger.log(f"   > Psych updates: {json.dumps(updates, ensure_ascii=False)}")

            a0_engine.apply_updates(updates)

            idx = evaluation.get("objective_choice", 0)
            idx = max(0, min(idx, len(choices) - 1))
            selected = choices[idx]
            current_node = a3_storytree.get_node(selected.next_node_id)

            logger.log(f"   ✅ DDM selection: {selected.text} -> {current_node.topic}")

            logger.record_daily_event(day, "evaluation", evaluation)
            logger.record_daily_event(day, "final_choice", {
                "index": idx,
                "text": selected.text,
                "next_node_id": current_node.node_id
            })

            logger.log(f"\n📝 [A5] Archiving day-{day} memory...")
            summary = a5_memory.archive_day(
                day=day,
                topic=current_node.topic,
                chat_log=chat_log
            )
            logger.log(f"   > Memory archived: {summary}")
            logger.record_daily_event(day, "memory_archived", summary)

        else:
            logger.log("❌ A4 evaluation interrupted", level="ERROR")
            break

    logger.separator("🎉 Experiment Finished")
    final_state = a0_engine.get_current_state()

    eval_context = flatten_psych_state(final_state["psychological_state"])

    ending_title = "Unknown Ending"
    ending_desc = "..."

    for rule in config.ENDING_RULES:
        try:
            if eval(rule["condition"], {}, eval_context):
                ending_title = rule["title"]
                ending_desc = rule["description"]
                break
        except Exception:
            continue

    logger.log(f"\n🏆{ending_title}\n{ending_desc}")
    logger.save_structured_data()


if __name__ == "__main__":
    main()
