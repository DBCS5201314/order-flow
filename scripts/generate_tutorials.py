"""Generate bundled, valid Order Flow tutorials using the production serializer."""
from datetime import datetime,timezone
from pathlib import Path
import sys
from uuid import NAMESPACE_URL,uuid5
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.models.document import validate
from app.storage.toml_store import serialize


def make_tutorial(language):
    english=language=='en'
    def text(zh,en):return en if english else zh
    def ident(key):return str(uuid5(NAMESPACE_URL,'orderflow/tutorial/'+language+'/'+key))
    document=dict(metadata=dict(format='order-flow',format_version=1,document_id=ident('document'),
        name=text('Order Flow 使用教程','Order Flow Tutorial'),
        created_at=datetime(2026,11,26,tzinfo=timezone.utc),editing_seconds=0),
        orders=[],text_blocks=[],notes=[])
    def order(key,zh,en,parent=None,expanded=True,color=None):
        item=dict(id=ident(key),name=text(zh,en),expanded=expanded)
        if parent:item['parent_id']=ident(parent)
        if color:item['color']=color
        document['orders'].append(item)
    def block(key,owner,zh_title,en_title,zh,en,expanded=True,color=None):
        item=dict(id=ident(key),order_id=ident(owner),name=text(zh_title,en_title),content=text(zh,en),expanded=expanded)
        if color:item['color']=color
        document['text_blocks'].append(item)
    def note(key,zh_title,en_title,zh,en,expanded=True,color=None):
        item=dict(id=ident(key),name=text(zh_title,en_title),content=text(zh,en),expanded=expanded)
        if color:item['color']=color
        document['notes'].append(item)

    order('welcome','01 欢迎使用','01 Welcome')
    block('welcome-layout','welcome','从三栏开始','Start with Three Panels',
        '欢迎！这份教程本身就是一个可以编辑、拖动和保存的 Order Flow 文档。\n\n左侧：条例负责组织层级。\n中间：只显示当前条例直接关联的文本。\n右侧：便签属于整个文档，切换条例也不会消失。\n\n新手先试下一张卡。找功能可直接点左侧的子条例。内置教程原件会保留；Ctrl+S 会让你选择练习副本的保存位置。',
        'Welcome! This tutorial is a real Order Flow document. You can edit, drag and save a practice copy.\n\nLeft: Orders organize the hierarchy.\nCenter: Text belongs directly to the selected order.\nRight: Notes belong to the whole document and stay visible when you switch orders.\n\nTry the next card, or use the child orders as a topic index. The bundled original is protected; Ctrl+S asks where to save your practice copy.',color='#8DCBFF')
    block('welcome-try','welcome','立即试一下','Try It Now',
        '1. 双击这个卡片的名称，输入新名称，再按 Enter；Esc 可以取消。\n2. 在这段正文末尾输入“你好，Order Flow！”\n3. Ctrl+Z 撤销输入，Ctrl+Y 重做。\n4. 点击左侧“02 条例层级”，进入下一节。',
        '1. Double-click this card title, rename it, and press Enter. Esc cancels.\n2. Add “Hello, Order Flow!” at the end of this text.\n3. Press Ctrl+Z to undo, then Ctrl+Y to redo.\n4. Select “02 Order Hierarchy” on the left.')
    block('welcome-collapsed','welcome','展开这个提示','Expand This Tip',
        '你已学会展开卡片！右侧箭头收起时，正文仍完整保留。\n需要更多编辑空间时，拖动卡片右下角的 ⋯ 调整正文高度，上下都可拖动；双击 ⋯ 恢复自动高度。\n以后可通过“文件 → 打开使用教程”或 F1 重新打开一份干净教程。',
        'You have expanded a card! Collapsing hides content without deleting it.\nDrag the ⋯ grip at the lower right up or down to resize an editor. Double-click ⋯ to restore automatic height.\nOpen a fresh tutorial later with File → Open Tutorial or F1.',expanded=False,color='#C5B4FF')

    block('jump','welcome','想试新功能？从这里选','Find a feature',
        '点左栏对应的标题。看不到子项时，点父条例右侧的箭头。\n02　跨标签复制、剪切与模板\n03.1　图片、表格、Ctrl+D\n07.1　保存版本、比较、密码、旧文件\n07.2　AI 写作、Markdown 和 TOML 示例\n07.3　邀请同伴、权限、断线\n07.4　文件位置、恢复、保存冲突\n\n若左栏不见了，选「设置 → 恢复默认布局」。',
        'Select a heading on the left. Click its parent’s arrow to reveal hidden items.\n02  Copy, cut and templates across tabs\n03.1  Images, tables and Ctrl+D\n07.1  Versions, passwords and older files\n07.2  AI writing, Markdown and TOML examples\n07.3  Invitations, permissions and disconnects\n07.4  File locations, recovery and conflicts\n\nMissing the left panel? Choose Settings → Reset Layout.',color='#80E3E6')

    order('hierarchy','02 条例层级','02 Order Hierarchy',color='#80E3E6')
    block('hierarchy-parent','hierarchy','父条例也有文本','Parents Have Text Too',
        '这段文字直接属于“02 条例层级”这个父条例。\n\n操作：\n• 点击下面的“子条例 A”，观察中栏换成 A 的文本。\n• 点击“子条例 B”，观察中栏只显示 B 的文本。\n• 回到父条例，这段说明仍在。父、子条例的正文不会混在一起。\n\n条例卡片右侧只有一个展开箭头；没有子条例时箭头会变淡。',
        'This text belongs directly to the parent “02 Order Hierarchy”.\n\nTry this:\n• Select Child A to see only its text.\n• Select Child B to see only its text.\n• Return to the parent; these instructions are still here.\n\nParents and children can each have their own text. Only the single arrow on the right expands an order; it is disabled on a leaf.')
    order('child-a','子条例 A','Child A',parent='hierarchy',expanded=False)
    block('child-a-text','child-a','属于 A 的正文','Text for Child A',
        '这里是子条例 A 的正文。\n点击 A 右侧箭头，会出现孙条例。\n\n练习：在 A 的加号上按左键，新增一个直接子条例。新建后可立即重命名。\n普通右键菜单还能“添加同级条例”。',
        'This is Child A’s own text. Expand A with its right-hand arrow to reveal the grandchild.\n\nPractice: left-click A’s ＋ to create a direct child and rename it.\nThe regular context menu can also add a sibling order.')
    order('grandchild','孙条例','Grandchild',parent='child-a',color='#9CE7BA')
    block('grandchild-text','grandchild','多级结构','Multiple Levels',
        '你已经进入第三层。条例可以继续嵌套。\n收起祖先只会隐藏后代，不会删除后代及正文。\n如果收起当前选中条例的祖先，程序会选中该祖先。',
        'You are at the third level. Orders can be nested further.\nCollapsing an ancestor hides descendants without deleting their text.\nIf the selected descendant becomes hidden, its ancestor is selected instead.')
    order('child-b','子条例 B','Child B',parent='hierarchy')
    block('child-b-text','child-b','属于 B 的正文','Text for Child B',
        '这里只有 B 的正文。A、孙条例和父条例的文本都没有混入。\n可以随意切换条例，正在编辑的内容会保留。',
        'Only B’s text appears here. Text from A, the grandchild and the parent is kept separate.\nSwitch orders freely; your edits are retained.')

    block('clipboard-tree','hierarchy','练习一 · 跨标签复制','Practice 1 · Copy across tabs',
        '1. 单击左栏「子条例 A」的标题，按 Ctrl+C。即使折叠，子项也会一起复制。\n2. 按 Ctrl+N 打开空白标签，再按 Ctrl+V。展开副本，检查正文和子项。\n3. 单击副本标题，按 Ctrl+V 再粘贴一个同级副本。选中它按 Ctrl+Shift+V，把复制的条例放到它下面。\n\n在正文或单元格里，快捷键只操作文字或表格。要复制整张卡片，请先单击标题。',
        '1. Click the Child A title and press Ctrl+C. Its children are included even when collapsed.\n2. Press Ctrl+N, then Ctrl+V. Expand the copy and check its children and text.\n3. Click the copied title and press Ctrl+V to paste a sibling. Select it and use Ctrl+Shift+V to paste a child.\n\nIn text or a grid, shortcuts work on text or cells. Click the title first to copy the card.')
    block('clipboard-move','hierarchy','练习二 · 多选与安全移动','Practice 2 · Select and move',
        '按住 Ctrl 单击标题逐个选择，Shift 连选，Ctrl+A 选择当前栏可见卡片。父子同时选中只复制一次。\n\n按 Ctrl+X 标记，试试 Esc 取消，原件仍在。再次剪切，选好目标后按 Ctrl+V 才会移动。Ctrl+Z 联动撤销需要两个标签仍打开，并先撤销两边后续的修改。\n\n跨项目移动请先保存目标，再保存来源。放弃目标修改不会自动恢复原件。涉及联机的跨标签转移请使用复制，向房间粘贴需要房主或管理员权限。',
        'Ctrl-click titles to toggle, Shift-click for a range, or use Ctrl+A for visible cards. A selected child is copied once with its parent.\n\nPress Ctrl+X and try Esc to cancel. Cut again, choose a destination and press Ctrl+V to move. To undo with Ctrl+Z, keep both tabs open and undo later edits first.\n\nSave the destination before the source. Discarding the destination will not restore the source. Use copy across shared tabs. Only hosts and admins can paste into a room.')
    block('clipboard-formats','hierarchy','复制为 · 提纲、模板与 AI','Copy as · Outline, templates and AI',
        '点条例标题，打开「设置 → 卡片操作 → 复制为」，也可以右键标题。\n• 仅条例结构只保留层级。\n• 项目模板保留标题和表头，移除正文与图片。粘贴到新标签试试。\n• 选 Markdown 可粘贴给 AI，另有 TOML、纯文本和仅名称。\n\nCtrl+D 在原处创建自动编号的同级副本。加密项目默认仅在应用内复制，复制为明文前请确认内容可以公开。',
        'Click an order title and open Settings → Card actions → Copy as, or right-click it.\n• Order hierarchy only keeps the outline.\n• Project template keeps titles and table headers without body text or pictures. Try pasting into a new tab.\n• Use Markdown for AI tools, or choose TOML, plain text or names only.\n\nCtrl+D creates a numbered sibling. Encrypted projects use in-app copy by default. Review sensitive content before copying as plain text.')
    order('editing','03 文本卡片','03 Text Cards')
    block('editing-how','editing','添加、插入、删除','Add, Insert and Delete',
        '• 中栏标题的 ＋：在当前条例末尾添加文本卡片。\n• 文本卡片的 ＋ 左键：在本卡片后插入一张卡片。\n• 卡片的 ＋ 右键：弹出删除确认，默认选择「否」。\n• 即使空卡片也会确认；误删后 Ctrl+Z 可以恢复。\n• 双击名称或 F2 重命名；名称太长时悬停可看完整名称。\n\n练习：添加一张空卡片，改名、输入一句话、删除，再撤销恢复。',
        '• Center-panel ＋ appends a text card to the selected order.\n• Left-click a card’s ＋ to insert after that card.\n• Right-click its ＋ to request deletion. No is the default.\n• Even empty cards require confirmation here. Ctrl+Z restores a deletion.\n• Double-click or F2 renames; hover over an elided title to read it.\n\nPractice: add a card, rename it, write a sentence, delete it, and undo.')
    block('editing-plain','editing','纯文本示例','Plain-text Example',
        '这张卡片可直接编辑。下面的字符都应原样保留：\n\n中文 English 😀\n  开头有两个空格。\n制表符：\t下一列\n引号："hello"；反斜杠：C:\\资料\\笔记\n\n**这仍是纯文本** <b>也不会渲染</b>\n\n复制、剪切、粘贴和全选使用 Ctrl+C / X / V / A。',
        'Edit this card directly. These characters are kept as plain text:\n\nEnglish 中文 😀\n  Two leading spaces.\nTab:\tNext column\nQuotes: "hello"; backslashes: C:\\Notes\\Draft\n\n**Still plain text** <b>No rendering</b>\n\nUse Ctrl+C / X / V / A for Copy, Cut, Paste and Select All.',color='#9CE7BA')
    block('editing-wrap','editing','高度与滚动','Height and Scrolling',
        '用右侧箭头展开这张卡片。\n拖动右下角 ⋯ 调整编辑区高度。长正文会在编辑器内部滚动。\n拖动三栏之间的分隔线，也能为正文腾出空间。\n正文有焦点时 Delete 只删除文字，不会删除卡片。',
        'Expand this card with its arrow.\nDrag the lower-right ⋯ grip to resize the editor. Long text scrolls inside.\nDrag the dividers between panels to make room for writing.\nDelete removes only text while an editor has focus.',expanded=False)

    order('notes','04 独立便签','04 Independent Notes')
    block('notes-how','notes','试着切换条例','Switch Orders and Watch',
        '看看右侧“学习清单”和“便签练习”。\n\n1. 在“便签练习”中输入一项待办。\n2. 切换左侧任意条例。\n3. 回来检查：便签文字、顺序和展开状态仍在。\n\n便签属于当前文档，不属于当前条例。不同文件不共享便签。\n便签的添加、删除、重命名、展开、颜色和拖动规则与文本卡片相同。',
        'Look at Checklist and Note Practice on the right.\n\n1. Add a task to Note Practice.\n2. Select any other order.\n3. Check again: notes keep their text, order and expansion state.\n\nNotes belong to this document, not to an order. Separate files do not share notes.\nAdd, delete, rename, expand, color and reorder notes like text cards.')

    order('moving','05 拖动与层级','05 Reorder and Move',expanded=False)
    block('moving-how','moving','排序与改变父级','Reorder vs Change Parent',
        '先展开本条例，找到“练习 A / B / C”。\n\n排序：只拖动标题栏中左侧的同色系六点圆角长方形手柄，把练习 C 放到 A 前面。只有同级条例可以这样排序。\n改层级：在练习 B 的普通右键菜单中选“降低层级”，让它成为前一个同级的子条例；再用“提升层级”移回。\n也可“移动到指定父条例”或“移动到根级”。不能移到自身或自己的后代。\n\nEsc 取消拖动，Ctrl+Z 撤销结构操作。双击标题是重命名，不会额外展开条例。',
        'Expand this order to reveal Practice A / B / C.\n\nReorder: drag only the tonal six-dot rounded rectangular handle at the middle-left of the header. Move C before A. Orders can only be dragged among siblings.\nChange hierarchy: right-click B and choose Demote to make it a child of the preceding sibling. Promote moves it back out.\nYou can also choose Move to Parent or Move to Root. An order cannot move into itself or a descendant.\n\nEsc cancels a drag; Ctrl+Z undoes a structural change. Double-clicking a title renames rather than expands it.')
    for key,zh,en,color in [('practice-a','练习 A','Practice A','#8DCBFF'),('practice-b','练习 B','Practice B','#9CE7BA'),('practice-c','练习 C','Practice C','#FFA6B7')]:
        order(key,zh,en,parent='moving',color=color)
        block(key+'-text',key,'随条例一起移动','Text Moves with Its Order',
            '移动这个条例后，这段正文仍属于它。\n你可以删除本练习条例，再按 Ctrl+Z 恢复它及其正文。',
            'This text stays attached to its order when it moves.\nYou can delete this practice order, then Ctrl+Z to restore both order and text.')

    order('appearance','06 配色与语言','06 Colors and Language')
    block('appearance-colors','appearance','调整你喜欢的配色','Choose Your Colors',
        '整体主题：设置 → 偏好设置 → 外观 → 主题。\n海洋蓝、极简浅色、深色、晴空、薄荷、暖阳都可预览。\n\n分栏：外观页可单独调整条例栏、文本栏、便签栏的背景与强调色，颜色对话框支持 HEX。\n单卡：普通右键 → 设置颜色。可选明亮预设、自定义，或恢复默认颜色。\n\n同页还能调整字体、字号、卡片间距；三栏之间的分隔线可以拖动。\n已独立设色的卡片保持原色，恢复默认后才跟随全局主题。\n全局主题保存在软件本地；独立卡片颜色随各自文档保存。点「应用」保存并继续调整，「确定」保存并关闭。「取消」只还原上次应用后的改动。',
        'Theme: Settings → Preferences → Appearance → Theme.\nTry Ocean Blue, Minimal Light, Midnight, Clear Sky, Mint Garden or Warm Sunshine.\n\nPanels: customize each panel background and accent. The color dialog supports HEX.\nCards: right-click → Card Color. Use a bright preset, a custom color, or Reset Card Color.\n\nThe same page controls fonts and card spacing. Drag the panel dividers to resize columns.\nIndividually colored cards keep their color; Reset Card Color makes them follow the theme.\nGlobal appearance stays in local settings; card colors stay in the document. Apply saves and keeps Preferences open. OK saves and closes. Cancel discards only changes since the last Apply.',color='#FFC69B')
    block('appearance-language','appearance','切换中英文','Switch Chinese / English',
        '设置 → 语言 / Language → English / 简体中文。重启后记住选择。\n界面标签会切换，但已有卡片名称和正文不会被翻译。\n\n想阅读英语教程：切换到 English 后，按 F1（或 File → Open Tutorial）重新打开教程。教程会在新标签页打开，原有练习保留在旧标签页。',
        'Settings → Language / 语言 → English / 简体中文. The choice is remembered.\nUI labels change; existing card titles and content are not translated.\n\nFor the Chinese tutorial, switch to 简体中文 and press F1 (or 文件 → 打开使用教程). The tutorial opens in a new tab and your existing practice remains in its own tab.')

    order('saving','07 保存与安全','07 Save and Recover')
    block('saving-copy','saving','把教程保存成自己的项目','Save a practice project',
        '1. 按 Ctrl+S，保存为「练习.ofd」。默认目录是「文档/Order Flow」。\n2. 修改一张卡片，文件名旁会出现 *。再按 Ctrl+S，确认星号消失。\n3. 用 Ctrl+W 关闭这个标签，按 Ctrl+O 找到练习文件。重新打开，核对刚才的修改。\n\nCtrl+Shift+S 另存新副本。需要分享时，先看 07.1 的历史与隐私说明。导出 Markdown 或 TOML 后仍要保存项目。',
        '1. Press Ctrl+S and save Practice.ofd in Documents/Order Flow.\n2. Edit a card. An asterisk appears beside the filename. Press Ctrl+S again and check that it disappears.\n3. Close this tab with Ctrl+W. Use Ctrl+O to reopen Practice.ofd and check the edit.\n\nCtrl+Shift+S saves a separate copy. Before sharing, check the history advice in 07.1. Exporting Markdown or TOML does not save the project.')
    block('saving-files','saving','文件位置与回收站','Locations and trash',
        '打开和另存为窗口底部显示完整路径。文件被占用时可以重试。若仍保存失败，不要关闭标签页，用 Ctrl+Shift+S 换个名称或目录另存。\n\n在文件列表中选中未打开的 .ofd 或文件夹，按 Delete 或右键选择「移到回收站」。确认后，项目和全部内置版本会一起移入回收站。移除文件夹会同时移除所有子目录及未显示的文件。文件名输入框内的 Delete 只删除文字。',
        'Check the full path at the bottom of the Open or Save As window. Retry a busy file. If saving still fails, keep the tab open and use Ctrl+Shift+S to save under another name or location.\n\nSelect a folder or a closed .ofd in the file list and press Delete or right-click and choose Move to Trash. Confirm to move the project and all its versions together. Moving a folder includes every subfolder and hidden file. Delete in the filename field only removes text.')
    block('saving-recovery','saving','关闭标签还是退出软件？','Close a tab or quit the app?',
        'Ctrl+N 新建，Ctrl+O 打开，原项目留在自己的标签里。切换标签后，只有前台选中的文档继续计时。\n\n标签页 × 或 Ctrl+W 关闭当前项目。首次点窗口 × 可选择收至托盘或直接退出。收至托盘后联机仍在继续。要完全退出，请选「文件 → 退出软件」。关闭项目或真正退出时，会提示处理未保存修改。\n\n设置 → 偏好设置 → 保存，可关闭托盘或调整启动时重开标签。加密文件请用 Ctrl+O 手动打开，输入密码。',
        'Ctrl+N creates a project. Ctrl+O opens one. Your other tabs stay open. Only the active foreground tab counts writing time.\n\nThe tab × or Ctrl+W closes a project. On first closing the window, choose whether to use the system tray or quit. Rooms stay connected in the tray. Choose File → Exit to quit. Closing a project or quitting prompts you about unsaved changes.\n\nSettings → Preferences → Save controls the tray and reopening tabs at startup. Use Ctrl+O and your password to reopen an encrypted file.')
    block('saving-finish','saving','现在开始你的文档','Start Your Own Document',
        '完成清单：\n□ 创建并重命名条例\n□ 给一个条例添加两张文本卡片\n□ 练习展开、拖动和层级调整\n□ 添加独立便签并设置颜色\n□ 保存练习，关闭后重开核对内容\n\n完成后选 文件 → 新建（Ctrl+N），开始空白文档。以后按 F1 可再次打开干净教程。',
        'Checklist:\n□ Create and rename an order\n□ Add two text cards to one order\n□ Expand, reorder and change hierarchy\n□ Add an independent note and a card color\n□ Save the practice copy and reopen it\n\nChoose File → New (Ctrl+N) to begin your own blank document. F1 always opens a fresh tutorial.',color='#C5B4FF')

    note('checklist','学习清单','Checklist',
        '□ 阅读 01 欢迎使用\n□ 练习条例层级\n□ 编辑两张文本卡片\n□ 试用便签与拖动\n□ 调整颜色与语言\n□ Ctrl+S 保存练习副本',
        '□ Read the welcome\n□ Practice hierarchy\n□ Edit two text cards\n□ Try notes and dragging\n□ Choose colors/language\n□ Save a practice copy',color='#FFE189')
    note('note-practice','便签练习','Note Practice',
        '在这里写一条待办，然后切换条例。\n看看我是否还在！',
        'Write a task here, then select another order.\nI will still be here!',color='#9CE7BA')
    note('quick-tips','操作速查','Quick Tips',
        '六点手柄拖动；标题双击重命名。\n卡片加号左键添加、右键确认删除。\nCtrl+S 保存；Ctrl+Z 撤销。\n点标题后 Ctrl+C 复制，Ctrl+V 同级粘贴，Ctrl+Shift+V 粘贴为子级。\nF1 重新打开教程。',
        'Drag the handle; double-click a title to rename.\nLeft-click a card’s ＋ to add, right-click to confirm deletion.\nCtrl+S saves; Ctrl+Z undoes.\nClick a title, Ctrl+C to copy, Ctrl+V for siblings, Ctrl+Shift+V for children.\nF1 opens the tutorial.',expanded=False,color='#8DCBFF')
    order('media','03.1 表格与图片','03.1 Tables and images',parent='editing',color='#80E3E6')
    block('media-demo','media','试着插入一张图片','Try adding an image',
        '在文本栏点击「图片」（Ctrl+Shift+P），选择一张 PNG、JPEG 或 WebP（每张不超过 6 MiB、2400 万像素）。点击图片打开完整预览。滚轮或 + / - 缩放，按住左键拖动。按 1 查看原图 100%，按 0 看全图，双击可切换。F11 全屏，Esc 退出全屏，再按一次关闭。\n\n用下方按钮替换。图片随 .ofd 保存，移动原图不会影响项目。\n\n选中本条例，按 Ctrl+D，子条例、颜色、图片和表格一同复制。修改副本不会改变原卡片，Ctrl+Z 可撤销。',
        'Click Image in the Text panel (Ctrl+Shift+P). Pick a PNG, JPEG or WebP up to 6 MiB and 24 megapixels. Click the image to open it. Zoom with the wheel or + / -, then drag to pan. Press 1 for 100%, 0 to fit, or double-click to switch. F11 toggles full screen. Esc leaves full screen, then closes the preview.\n\nUse Replace image to change the picture. The original is embedded in your .ofd.\n\nSelect this order and press Ctrl+D to duplicate its branch, including colors, images and tables. The copy is independent. Ctrl+Z undoes the duplication.')
    block('grid-how','media','从 Excel 粘贴','Paste from Excel',
        '点击文本栏的「表格」（Ctrl+Shift+T）添加新表。试着在下方双击单元格或按 F2，Enter 确认，Esc 取消，Alt+Enter 换行。拖动框选后按 Ctrl+C 复制，选中起点再按 Ctrl+V 可粘贴多行多列。右键可插入行列或复制为 Markdown。\n\n点「放大编辑」修改表头和多处内容，第一行是表头。确认后按一次 Ctrl+Z 可撤销整批修改。联机编辑见 07.3。图片仍需离线添加和替换。',
        'Click Table in the Text panel (Ctrl+Shift+T) to add a table. Double-click a cell below or press F2. Enter confirms, Esc cancels and Alt+Enter adds a line break. Drag to select a range, copy with Ctrl+C and press Ctrl+V at a starting cell. Right-click to insert rows or columns or copy as Markdown.\n\nChoose Expand to edit for the header and batch changes. Row one contains headers. After confirmation Ctrl+Z undoes the batch. See 07.3 for shared tables. Add or replace images offline.')
    block('grid-demo','media','行程','Schedule','| 日期 | 地点 |\n| --- | --- |\n| 周一 | 渡口 |','| Day | Location |\n| --- | --- |\n| Monday | Pier |',color='#9CE7BA')
    document['text_blocks'][-1]['of_table']=True
    order('history','07.1 版本与加密','07.1 History and encryption',parent='saving',color='#C5B4FF')
    block('versions','history','保存两个版本，再试着恢复','Create two versions and restore one',
        '先按 Ctrl+S 另存为自己的 .ofd。点击联机右侧的「版本」，输入名称和说明，创建第一版。修改正文后创建第二版。点选第一版，通过「版本对比」选择第二版或当前内容，再点「恢复为新副本」。\n\n快照包含未保存内容，创建时立即写入文件。当前正文仍要 Ctrl+S 保存。历史随文件移动，另存为可选择保留历史。分享前使用文件 → 导出无历史副本。无历史副本保留密码保护。删除历史不会清除已有备份和副本。局域网房间只同步当前项目。',
        'Save your own .ofd with Ctrl+S. Open Versions beside Connect. Name a version and create it. Edit a card and create another. Select the first, compare it with the second version or current draft and restore a copy.\n\nSnapshots immediately store even unsaved edits. Ctrl+S still saves the current draft. History travels with the file, with a choice on Save As. File → Export without history keeps password protection. Deleting history does not erase existing backups or copies. Rooms sync only the current project.')
    block('migration','history','打开旧版 .ofd','Opening older projects',
        '可直接打开旧版 .ofd。首次覆盖前，同目录自动保留 .v1.ofd 明文原件；已有同名文件会改用编号。首次给旧项目加密须另存新文件，原件仍为明文。新文件不能用旧程序打开。旧版快照可在原电脑的版本页手动导入。',
        'Open legacy .ofd files directly. The first upgrade keeps an unencrypted .v1.ofd alongside the project, adding a number if needed. Encrypting a legacy project requires a new file and leaves the original unencrypted. Older apps cannot read the new container. Import local snapshots on the original machine.')
    block('crypto','history','密码保护','Password protection',
        '文件 → 文件加密与密码，输入并确认至少 8 位密码。按 Ctrl+W 关闭标签，再按 Ctrl+O 打开文件验证密码。再次进入可改密，验证旧密码后将新密码留空可解除加密。\n\n请妥善保管密码，丢失无法找回。加密保护项目正文、图片、版本和新恢复草稿。已有明文副本、历史备份和已导出文件不会自动加密。托盘隐藏不会锁定项目。',
        'File → File encryption and password. Confirm a password of at least eight characters. Close the tab with Ctrl+W and reopen the file with Ctrl+O to verify. To change or remove the password, verify the old one and enter a new one or leave it blank.\n\nThere is no password reset. Encryption covers the file, images, versions and new recovery drafts. Existing plaintext copies, backups and exports stay readable. The tray does not lock the app.',color='#FFE189')
    order('exchange','07.2 导入与导出','07.2 Import and export',parent='saving',color='#8DCBFF')
    block('md','exchange','给 AI 或同事的 Markdown','Markdown for AI or colleagues',
        '文件 → 导入与导出 → Markdown → 复制 AI 提示词。粘贴到 AI 对话里，另起一行写任务，例如“把下方会议记录整理成决定和待办，用表格列出负责人，未决问题放便签”，再附上脱敏材料。将回答正文存成 UTF-8 的 .md 文件。提示词随界面语言切换，输出语言可另行指定。用 # 项目、## 条例、**卡片** 各占一行，标题末尾可写 <!-- blue -->。文件 → 导入与导出，选择导入、Markdown，选择图片和颜色选项。\n\nCtrl+Shift+I 打开导入，Ctrl+Shift+E 打开导出。默认保留结构和颜色。只想阅读可取消「结构化 Markdown」，此时不带颜色标记。折叠内容也会导出。勾选便签前先检查是否有私人内容。',
        'Use File → Import and export → Markdown → Copy AI prompt. Paste it into the chat, add your task (e.g. “Summarize decisions, put owners in a task table and open questions in notes”) and append sanitized material. Save the response as UTF-8 .md. The prompt follows the interface language. You can request a different output language. Write # Project, ## Order and **Card** on separate lines. Append <!-- blue --> for color. File → Import and export opens a new project from Markdown. Choose image and color options.\n\nCtrl+Shift+I opens import. Ctrl+Shift+E opens export. Structure and colors are on by default. Disable structured Markdown for reading without color tags. Collapsed content is included. Check your notes for private information before including them.')
    block('io','exchange','配置与图片','Configuration and images',
        '选择 TOML 导入时，表转为条例，键值转为文本框，同列的表数组转为表格。导出时请保持列名唯一、非空。\n\n两种格式都可略过图片，或选择 Base64 内嵌原图。Base64 会增加体积，可能带有拍摄位置。导出文件为明文，不带版本历史。导入只读取内嵌图片。',
        'TOML sections become orders, keys become cards and uniform arrays of tables become grids. Use unique, nonempty column names.\n\nEither format can skip images or embed originals as Base64. Base64 adds size and may retain location metadata. Exports are plaintext without version history. Only embedded images are imported.',color='#FFC69B')
    block('md-sample','exchange','动手试 · 四行 Markdown','Try four lines of Markdown',
        '把下一张卡片的正文复制到 UTF-8 文件「练习.md」。打开「文件 → 导入与导出」，选择导入和 Markdown，勾选颜色。新标签里应该有一条蓝色条例和一张文本卡。\n\n导入默认保留标题中的数字。只有清理旧版阅读文件时才勾选「移除旧版条例和便签编号」。\n\n项目标题只能有一个。## 至 ###### 最多五层，不跳级。正文中若有独立一行 **加粗文字**，请在行首加反斜杠，避免被识别为新卡片。',
        'Copy only the next card’s body to a UTF-8 file named Practice.md. Choose File → Import and export, import Markdown and keep colors. Look for one blue order and one text card in a new tab.\n\nImport keeps numbers in titles by default. Select “Remove legacy order and note numbers” only for older reading exports.\n\nUse one project title and up to five order levels from ## through ###### without skipping levels. Prefix a standalone **bold line** with a backslash to keep it in the body.',expanded=False)
    block('md-code','exchange','可复制 · 练习.md','Copy · Practice.md',
        '# 雾港\n## 渡口 <!-- blue -->\n**开场**\n凌晨两点，钟响了三声。',
        '# Fog Harbor\n## Pier <!-- blue -->\n**Opening**\nAt two in the morning, the bell rang three times.')
    block('toml-sample','exchange','动手试 · 数值还是字符串？','Try a number and a string',
        '复制下一张卡片的正文为「练习.toml」，导入时选 TOML。检查 server 下的 port 与 code。8080 是整数，"001" 使用引号保留前导零。修改端口后导出到新文件，对照结果。\n\n同一条例下键名需要唯一，不能与子表同名。TOML 配置不保留注释、颜色和版本。普通 .toml 请用导入，Ctrl+O 用于 .ofd 项目。',
        'Save the next card’s body as Practice.toml and import it as TOML. Under server, compare port and code. The integer 8080 is unquoted. Quotes preserve the leading zeros in "001". Change the port, export to a new file and check the result.\n\nUse distinct keys and table names in each section. Configuration exports omit comments, colors and versions. Import .toml files here and use Ctrl+O for .ofd projects.',expanded=False)
    block('toml-code','exchange','可复制 · 练习.toml','Copy · Practice.toml',
        '[server]\nport = 8080\ncode = "001"','[server]\nport = 8080\ncode = "001"')
    block('tray','exchange','关闭和退出','Close and quit',
        '系统托盘可用时，首次点窗口 × 会询问关闭方式。选择收至托盘后，若找不到图标，可在 Windows 任务栏右下角展开隐藏图标。点击图标恢复，右键退出。设置 → 偏好设置 → 保存中可以关闭此功能。',
        'When a tray is available, choose what × does on first close. If you choose the tray, check the hidden icons on the Windows taskbar. Click the icon to restore or right-click to quit. Change this in Settings → Preferences → Save.')

    order('room','07.3 局域网协作','07.3 LAN collaboration',parent='saving',color='#80E3E6')
    block('host','room','两台电脑试一次只读分享','Try a read-only room',
        '房主先保存练习项目，选中要共享的标签，点击「联机 → 创建房间」。选择只读分享，填写昵称和房间密码。只有当前项目会共享，其他标签和版本历史不会发送。成员可阅读共享内容，别用私密文件练习。\n\n从「房间成员」复制完整邀请链接，通过可信渠道核对证书指纹，另行发送密码。另一台电脑在「联机 → 加入房间」输入链接、昵称和密码。连接失败先看「联机指南」。',
        'Save a practice file and select its tab. Open Connect → Create Room. Choose read-only sharing, a nickname and a room password. Only that project is shared. Other tabs and history stay private. Use non-sensitive sample content.\n\nCopy the full invitation link from the members page. Verify the certificate fingerprint through a trusted channel and send the password separately. On the second computer, open Connect → Join Room and enter the link, nickname and password. See Connection guide if joining fails.')
    block('roles','room','谁能改什么？','Who can edit?',
        '房主在「房间成员」选人，选择角色并点「应用权限」。查看「当前权限」核对结果。\n• 只读成员可查看。\n• 编辑成员在协作模式下可改标题和正文。\n• 管理员还可增删条例、调整结构和颜色。只读分享时管理员仍可编辑。\n\n试试分别编辑两张卡。同一张卡一次只允许一人编辑。表格锁定整张卡，其他人可查看、复制或编辑另一张表。单元格确认后同步。放大编辑时，点确定提交并交还编辑权，点取消放弃。新增和删除整张表格卡需要房主或管理员权限。按住 F8 查看成员状态，松手收起。双击成员可跳到其位置，房间聊天只用于当前会话。',
        'The host selects a member, chooses a role and clicks Apply access. Check Current access.\n• Viewers can read.\n• Editors can change titles and text in collaboration mode.\n• Administrators can also add, remove and rearrange orders and change colors. They can still edit in read-only rooms.\n\nTry editing separate cards. One person edits a given card at a time. A lock covers the entire table. Others can view, copy or edit a different table. Confirm a cell to sync. In the expanded editor, OK submits the batch and Cancel discards it. Only the host and admins can create or delete table cards. Hold F8 for status. Double-click a member to jump to their position. Room chat lasts for this session.')
    block('sync','room','同步后还要保存','Save after syncing',
        '“修改已同步”表示房主已收到修改。联机标签暂停自动保存，房主检查后按 Ctrl+S 才正式存盘。私人标签仍按原设置工作。\n\n断线后先保留本地草稿。能保存副本时先另存，再手动加入，核对未同步修改。成员下载和导出通常需要房主授权。含大图的项目可能超过 2 MiB 联机限制，可先用小项目测试。',
        'Synced means the host received your changes. Autosave pauses on the shared tab. The host reviews the draft and presses Ctrl+S to write it to disk. Private tabs keep their own settings.\n\nAfter disconnecting, keep your draft. Save a copy if available before rejoining manually and checking unsynced edits. Members normally need host permission to export. Large images can exceed the 2 MiB room limit. Test with a small file first.',color='#FFE189')
    order('rescue','07.4 文件与恢复','07.4 Files and recovery',parent='saving',color='#FFC69B')
    block('paths','rescue','项目保存到哪里？','Where is my project?',
        '初次打开、从教程导入或保存新文档时，默认进入「文档/Order Flow」。当前项目在软件目录外时，打开和导出优先使用项目所在目录。把鼠标放在右上角文件信息上可查看当前路径。升级前请把自己放在软件文件夹里的项目另存到文档目录。\n\n如果左栏或便签不见了，选择「设置 → 恢复默认布局」。',
        'The default folder is Documents/Order Flow. Open and export start beside an existing project outside the application folder. Hover over the file details at the top right to check the path. Save personal projects outside the app folder before upgrading.\n\nIf a side panel disappears, choose Settings → Reset Layout.')
    block('safety','rescue','撤销、备份、版本怎么选？','Undo, backups or versions?',
        '刚刚改错，按 Ctrl+Z 撤销，Ctrl+Y 重做。准备大改，先创建版本。自动保存只处理已有路径的项目，默认关闭。备份在覆盖前保留旧文件。异常恢复会周期性保存未存盘的编辑，可能缺少最后几秒的修改。\n\n设置 → 偏好设置 → 保存，可调整间隔和备份位置。设置 → 打开备份 / 恢复目录，可查看本机数据。若自定义了备份位置，请前往所选目录。',
        'Use Ctrl+Z to undo and Ctrl+Y to redo. Create a version before major changes. Autosave starts off and requires a file path. Backups preserve a previous save. Crash recovery periodically records unsaved edits and may miss the latest changes.\n\nSettings → Preferences → Save controls intervals and backup location. Settings → Open Backup / Recovery Folder opens local data. Check your chosen folder for custom backups.')
    block('conflict','rescue','遇到冲突，先留两份','Keep both copies',
        '如果文件被其他程序修改，先选「另存为」，换个文件名保留当前编辑，再打开原文件核对。「重新加载」会丢弃当前修改，「明确覆盖」可能替换磁盘上的新内容。\n\n异常退出后若出现恢复提示，优先查看恢复信息，恢复后另存副本。加密草稿需要密码。若要检查自动备份，先复制 .ofbak，再把复制件的扩展名改成 .ofd 打开，保留备份原件。',
        'When another app changes the file, choose Save As with a new name to keep your edits, then inspect the original. Reload discards the current edits. Overwrite may replace newer content on disk.\n\nIf a recovery prompt appears, inspect the details, restore the draft and save a copy. Encrypted drafts need the password. To inspect a backup, copy the .ofbak file and rename only the copy to .ofd before opening it.',color='#FFE189')
    validate(document)
    return document


if __name__=='__main__':
    root=Path(__file__).resolve().parents[1]
    for language in ('zh_CN','en'):
        path=root/'assets/tutorials'/f'tutorial.{language}.ofd'
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(serialize(make_tutorial(language)),encoding='utf-8')
        print(path.name)
