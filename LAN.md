# Order Flow 3.0 局域网联机

默认仍可完全离线使用。仅点击 **联机 / Connect** 主动创建或加入房间时启用网络。不注册账号、不依赖公网服务、不自动扫描或发现设备。

## 创建与加入

1. 打开需要分享的 `.ofd` 项目，点击设置旁的 **联机**，选择 **创建房间**。
2. 选定一个项目，选择 **协作编辑** 或 **只读分享**；填写昵称、6–128 字符的房间密码。默认不允许成员保存/导出副本。端口默认 37631，可更改。
3. 点击创建。房间成员页会显示本机局域网地址与邀请链接；多网卡时选择双方可达的地址。127.0.0.1 仅供同一台电脑测试。
4. 用可信方式向成员提供完整 `wss://地址:端口/#证书指纹` 邀请链接，并另行告知密码。成员点击 **加入房间**，粘贴完整链接、填写自己的昵称和密码。
5. 成员首次同步后在独立标签中打开共享项目，标签标注“联机”。其他私人标签不共享，浏览、选中、展开、滚动和栏宽也不互相控制。

Windows 首次使用时可允许应用通过**专用网络**防火墙；不需要关闭防火墙或要求管理员运行软件。同处同一 Wi-Fi 也可能因访客网络、无线客户端隔离、VPN 或企业策略而不可达，需要双方网络允许互访。

## 成员与权限

- 顶栏显示在线人数；再次点击联机即可查看成员列表、身份和所在卡片。
- 双击成员或点击“跳转到成员”，可切换到其所在条例/卡片；不自动跟随他人的浏览。
- 房主在成员列表中选人，在其下方的常驻“成员授权”下拉框选择管理员、编辑或只读，再点击“应用权限”；不需要成员退出/重进。只有房主可操作，不能修改房主身份。
- 表格“当前权限”和 F8 浮框显示有效权限：房间为只读分享时，普通编辑成员暂停编辑，管理员仍可编辑。个人编辑授权保留，恢复协作后恢复；个人被设为只读的成员不会随房间切回协作而自动提升。房间只读期间也可预先调整个人授权，说明文字标明何时生效。
- 入房间只决定初始授权：协作房间初始为编辑，分享房间初始为只读；后续由房主随时调整。副本导出权限和房间模式仍在房间设置中。
- 分享模式下普通成员只能查看，房主和管理员编辑实时同步；只广播有编辑权限成员的位置。
- 一次仅允许创建或加入一个房间；一间房共享一个项目。房间关闭后邀请失效，重新创建会生成新证书和指纹。

## 协作编辑

点击正文或双击卡片名称申请该卡片的编辑权，成功后即可输入。同一张卡片同时只允许一人编辑，不同卡片可以并行。编辑者昵称和颜色显示在卡片标题上。离开编辑区后释放编辑权；断线时由房主释放。

编辑成员只能修改已有卡片的名称和正文；房主可在成员页选择成员，将权限改为“管理员”并点击“应用权限”，也可随时撤回。管理员可创建、删除、排序、调整层级及修改卡片颜色，在只读分享时仍能编辑。管理员不能管理成员、结束房间或保存房主电脑上的正式项目，导出仍遵守房间授权。

所有人均遵守卡片锁，不能删除包含他人正在编辑卡片的子树，也不能移动被他人锁定的卡片。结构修改需等待已有修改确认；房主比较提交前的共享内容并验证新结构，遇到并发修改则拒绝这次结构提交并保留发起人的草稿，可保存副本后退出重进。不会用旧快照覆盖他人修改。每个人的展开状态和正文高度保留本地视图。

成员的文字光标、选区以及正文内鼠标位置按卡片和文字位置同步，显示昵称及颜色；不会传送私人标签、菜单、桌面或设置中的鼠标坐标。可以关闭“显示成员光标和鼠标”。不同窗口宽度下，鼠标标记定位到相应文字位置，而非逐像素屏幕镜像。

撤销仅针对自己的操作：字段内容不再匹配原操作时，拒绝撤销覆盖他人的后续修改；结构撤销要求当前共享内容仍与该操作的结果一致。进入/结束共享时清空该标签之前的撤销历史，避免旧整份快照回滚其他成员的工作。私人标签的撤销保持原行为。

## 同步、保存与断线

- “已同步”表示房主内存已接收，并不表示已写入磁盘。房主仍需 Ctrl+S 保存正式 `.ofd` 项目；联机项目暂停本机自动保存，手动保存仍按设置备份；私人标签页和异常恢复按原设置工作。结束共享后恢复自动保存偏好，从新间隔开始。
- 保存过程中，收到的成员修改会有界排队，文件保存完成后按顺序处理，避免旧文件快照覆盖新修改。
- 成员 Ctrl+S 保存独立副本，不切换共享目标，也不会覆盖房主项目。只有获准下载或有自己未同步草稿时才允许保存/导出。
- 断线后保留已收到的内容和未确认修改，标签标注“断线”；有未同步编辑时写入本地恢复记录。被拒绝的编辑或未提交名称会保留草稿，并暂停继续编辑，避免积累不明确的冲突。
- **先保存草稿副本，再点击“重新加入”**。重新加入使用新标签读取房主最新状态，旧断线标签保留供核对；不会自动把旧修改覆盖回房间。
- 每位成员的前台编写时长单独显示，不累加回房主的项目时长。
- 允许查看的文字仍可能被复制或截图；“禁止下载”是应用内操作权限，不是防泄露保护。

## 状态、聊天和使用范围

- 单击联机管理房间；按住 F8 在 Order Flow 标题下方居中显示只读信息浮框，松手/Esc/切换窗口收起，不改变三栏布局。
- 五栏分别为创建、加入、成员、聊天、联机指南。端口在高级设置，权限在房间设置。
- 其他成员修改的卡片显示未读标记，点击卡片或“查看未读修改”清除并定位；初始快照和自己的修改确认不计未读。
- 聊天为纯文本，最多 2000 字，每人每 2 秒最多 5 条；仅本会话保留最近 200 条，退出即清空，不写入项目或日志，新加入者不补发历史。
- 房间上限 12 人（含房主），序列化项目最多 2 MiB。完整快照同步，房主连续输入合并约 100ms；大型项目性能不作额外承诺。
- TLS 1.2+、临时证书和 SHA-256 指纹，密码经加盐挑战证明；不使用公网中继、账号、自动发现或代理。
- 项目容器 2 / 内部模型 1 / 协议 3（2.2.0 起，所有成员需要一起升级）。不支持自动重连、主持人迁移、局部共享、持久聊天或同卡片并行输入。

## 开发验证

```powershell
.\.venv\Scripts\python.exe scripts\network_process_probe.py --report reports\network-multiprocess.json
```

当前 Linux 已有真实 TLS 多客户端与三进程验证。Windows 脚本会检查两种 EXE 的本机联机能力，物理多电脑检查仍需在 Windows 执行。记录见 reports/README.md。

## English quick guide

Use the same LAN and protocol version 3. The host opens one project, creates a room with a nickname/password and view/edit mode, then copies the invitation from Members. Select a reachable IPv4 address; 127.0.0.1 is for the same computer only. Share and verify the full wss:// link and fingerprint through a trusted channel. Guests enter the link, nickname and password under Join Room.

Click Connect to manage, hold F8 for centered status, double-click a member to navigate, and use Room chat for session-only messages. The host selects a member below the roster, chooses Administrator, Editor or Viewer access and clicks Apply access without requiring rejoin. Current access reflects the room mode; individual grants are retained when collaboration is temporarily disabled. Administrators can add/delete/reorder cards, change hierarchy and colors, and edit during read-only sharing while respecting card locks. The host controls member access and official disk saves. Shared tabs and disconnected copies do not autosave locally; private tabs and recovery keep their preferences. The host uses Ctrl+S to confirm a save. Members edit separate locked cards. Syncing is distinct from saving. After disconnects, save a draft copy before manually rejoining in a new tab. Private tabs remain private; viewing permissions do not prevent copying visible text.

## 共享表格

请让房主和成员都使用支持表格同步的版本。房主和管理员可新建或删除整张表格卡。具有编辑权的成员可以修改已有表格的内容、表头和行列。只读成员可查看和复制。

- 双击单元格或按 F2 申请整张表格卡的编辑权。其他成员可以看见编辑者昵称。Enter、Tab 或移开焦点会提交，Esc 放弃。选区粘贴、剪切和清空按批次提交。另一张表格可同时编辑。
- 放大编辑会持续持锁。点确定提交一批修改，点取消放弃。联机时在卡片标题处单独改名。客户端修改等待房主确认后再交还编辑权。房主仍须按 Ctrl+S 正式保存。
- 如果编辑过程中失去权限或断线，未提交的单元格文字可从提示窗口复制。放大编辑窗口会禁止提交，请在关闭前复制需要保留的内容。重新加入后核对现有数据再修改。
- 共享项目仍有 2 MiB 限制。同步单位为整张表格的内容字段，不支持多人同时修改同一张表的不同单元格。

## 3.0 Alpha 5 卡片剪贴板

联机项目中的卡片粘贴、剪切和批量删除需要房主或管理员权限。剪切与删除会检查子项的编辑锁。成员复制卡片受下载权限控制。涉及联机的跨标签转移请使用复制。联机结构修改仍由房主端验证并同步。
