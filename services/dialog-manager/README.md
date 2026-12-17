# dialog-manager (LangChain + LangGraph MVP)

## Install

```bash
python3 -m pip install -r services/dialog-manager/requirements.txt
```

## Test

```bash
PYTHONPATH=services/dialog-manager:libs/common/providers/llm python3 -m unittest -v services/dialog-manager/tests/test_dialog_manager_langgraph.py
```

## Notes

- The orchestration graph is implemented in `services/dialog-manager/agent_graph/graph.py`.
- Runtime keeps event compatibility with `agent.state`, `agent.text.delta`, `agent.text.final`, `error`.
- MVP now supports `ui.action` (server -> client) and `client.action` (client -> server).
