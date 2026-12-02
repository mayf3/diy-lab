# 回滚入口（V2 验收期间保留）

- **旧版工作台（V1）**：`/Users/yanfenma/Documents/DIY/diy-lab-pcba/workbench/serve.py`
  （原 `feat/hardware-studio-a` 工作树，未删除、未改动）。
- **LaunchAgent 备份**：`~/Library/LaunchAgents/com.mayf3.hardware-workbench.plist.bak-v1-20261129`
  指向旧路径。回滚：

  ```bash
  cp ~/Library/LaunchAgents/com.mayf3.hardware-workbench.plist.bak-v1-20261129 \
     ~/Library/LaunchAgents/com.mayf3.hardware-workbench.plist
  launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/com.mayf3.hardware-workbench.plist
  launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.mayf3.hardware-workbench.plist
  ```

- **制造批准**：本版本在 HTTP 层禁用（`manufacturing_approval_disabled`）；
  隔离全链验收（`workbench/test_freeze_flow.py`）通过后，由本人在本机执行
  `python3 workbench/freeze.py ... --approve`。V1 从未提供制造入口，因此无回滚风险。
