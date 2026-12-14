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
        '欢迎！这份教程本身就是一个可以编辑、拖动和保存的 Order Flow 文档。\n\n左侧：条例负责组织层级。\n中间：只显示当前条例直接关联的文本。\n右侧：便签属于整个文档，切换条例也不会消失。\n\n按左侧 01 → 07 依次学习。内置教程原件会保留；Ctrl+S 会让你选择练习副本的保存位置。',
        'Welcome! This tutorial is a real Order Flow document. You can edit, drag and save a practice copy.\n\nLeft: Orders organize the hierarchy.\nCenter: Text belongs directly to the selected order.\nRight: Notes belong to the whole document and stay visible when you switch orders.\n\nFollow sections 01–07. The bundled original is protected; Ctrl+S asks where to save your practice copy.',color='#8DCBFF')
    block('welcome-try','welcome','立即试一下','Try It Now',
        '1. 双击这个卡片的名称，输入新名称，再按 Enter；Esc 可以取消。\n2. 在这段正文末尾输入“你好，Order Flow！”\n3. Ctrl+Z 撤销输入，Ctrl+Y 重做。\n4. 点击左侧“02 条例层级”，进入下一节。',
        '1. Double-click this card title, rename it, and press Enter. Esc cancels.\n2. Add “Hello, Order Flow!” at the end of this text.\n3. Press Ctrl+Z to undo, then Ctrl+Y to redo.\n4. Select “02 Order Hierarchy” on the left.')
    block('welcome-collapsed','welcome','展开这个提示','Expand This Tip',
        '你已学会展开卡片！右侧箭头收起时，正文仍完整保留。\n需要更多编辑空间时，拖动卡片右下角的 ⋯ 调整正文高度，上下都可拖动；双击 ⋯ 恢复自动高度。\n以后可通过“文件 → 打开使用教程”或 F1 重新打开一份干净教程。',
        'You have expanded a card! Collapsing hides content without deleting it.\nDrag the ⋯ grip at the lower right up or down to resize an editor. Double-click ⋯ to restore automatic height.\nOpen a fresh tutorial later with File → Open Tutorial or F1.',expanded=False,color='#C5B4FF')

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

    order('editing','03 文本卡片','03 Text Cards')
    block('editing-how','editing','添加、插入、删除','Add, Insert and Delete',
        '• 中栏标题的 ＋：在当前条例末尾添加文本卡片。\n• 文本卡片的 ＋ 左键：在本卡片后插入一张卡片。\n• 卡片的 ＋ 右键：删除本卡片，不会同时添加。\n• 正文非空时会确认删除；误删后 Ctrl+Z 可以恢复。\n• 双击名称或 F2 重命名；名称太长时悬停可看完整名称。\n\n练习：添加一张空卡片，改名、输入一句话、删除，再撤销恢复。',
        '• Center-panel ＋ appends a text card to the selected order.\n• Left-click a card’s ＋ to insert after that card.\n• Right-click its ＋ to delete; it never adds at the same time.\n• Non-empty text requires confirmation. Ctrl+Z restores a deletion.\n• Double-click or F2 renames; hover over an elided title to read it.\n\nPractice: add a card, rename it, write a sentence, delete it, and undo.')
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
        '整体主题：设置 → 偏好设置 → 外观 → 主题。\n海洋蓝、极简浅色、深色、晴空、薄荷、暖阳都可预览。\n\n分栏：外观页可单独调整条例栏、文本栏、便签栏的背景与强调色，颜色对话框支持 HEX。\n单卡：普通右键 → 设置颜色。可选明亮预设、自定义，或恢复默认颜色。\n\n同页还能调整字体、字号、卡片间距；三栏之间的分隔线可以拖动。\n已独立设色的卡片保持原色，恢复默认后才跟随全局主题。\n全局主题保存在软件本地；独立卡片颜色随各自文档保存。取消设置可还原预览。',
        'Theme: Settings → Preferences → Appearance → Theme.\nTry Ocean Blue, Minimal Light, Midnight, Clear Sky, Mint Garden or Warm Sunshine.\n\nPanels: customize each panel background and accent. The color dialog supports HEX.\nCards: right-click → Card Color. Use a bright preset, a custom color, or Reset Card Color.\n\nThe same page controls fonts and card spacing. Drag the panel dividers to resize columns.\nIndividually colored cards keep their color; Reset Card Color makes them follow the theme.\nGlobal appearance stays in local settings; card colors stay in the document. Cancel restores a preview.',color='#FFC69B')
    block('appearance-language','appearance','切换中英文','Switch Chinese / English',
        '设置 → 语言 / Language → English / 简体中文。重启后记住选择。\n界面标签会切换，但已有卡片名称和正文不会被翻译。\n\n想阅读英语教程：切换到 English 后，按 F1（或 File → Open Tutorial）重新打开教程。教程会在新标签页打开，原有练习保留在旧标签页。',
        'Settings → Language / 语言 → English / 简体中文. The choice is remembered.\nUI labels change; existing card titles and content are not translated.\n\nFor the Chinese tutorial, switch to 简体中文 and press F1 (or 文件 → 打开使用教程). The tutorial opens in a new tab and your existing practice remains in its own tab.')

    order('saving','07 保存与安全','07 Save and Recover')
    block('saving-copy','saving','保存你的练习副本','Save Your Practice Copy',
        '按 Ctrl+S：这份内置教程会要求“另存为”，请选择自己的位置，例如 文档\\教程练习.ofd。原件不会被覆盖。\n\n普通文档：Ctrl+S 保存；Ctrl+Shift+S 另存为新文件。\n文件名旁的 * 表示有未保存修改。\n关闭或退出前有修改时，会询问保存、不保存或取消；保存失败不会继续关闭。新建和打开会保留原标签页。\n\n交给 AI 阅读：文件 → 导出 Markdown（Ctrl+Shift+E），保留层级、标题、正文和便签，去掉内部 ID、颜色和时间等信息。折叠内容也会导出。导出不代替 OFD 项目保存，未保存修改仍需 Ctrl+S。',
        'Press Ctrl+S: the bundled tutorial asks for Save As. Choose your own location, such as Documents\\Tutorial Practice.ofd. The original stays protected.\n\nFor a regular document, Ctrl+S saves and Ctrl+Shift+S saves a new copy.\nA * beside the filename means unsaved changes.\nBefore Close or Exit, choose Save, Discard or Cancel. A failed save stops the close operation. New and Open keep existing tabs.\n\nFor AI reading, choose File → Export Markdown (Ctrl+Shift+E). It includes hierarchy, titles, text and notes, even when collapsed, and omits internal IDs, colors and times. Export does not replace saving the OFD project with Ctrl+S.')
    export_help = text(
        '\n\n1.1 配置导出：文件 → 导出 TOML 配置…。条例层级成为表路径，文本框名称成为键，正文自动识别整数、布尔、数组等 TOML 值；普通文字保留为字符串。数字要强制作为字符串时写双引号，例如 "8080"。便签导出到 [notes]；重名或键与表冲突会中止并提示。导出不会改变三栏布局或项目保存状态。',
        '\n\n1.1 configuration export: File → Export TOML Configuration…. Order paths become tables, text card titles become keys, and bodies are recognized as TOML values such as integers, booleans or arrays. Ordinary text stays a string. Use double quotes, such as "8080", to force a string. Notes use [notes]; conflicting names stop the export with a message. Export does not change the layout or project save state.')
    document['text_blocks'][-1]['content'] += export_help
    block('saving-recovery','saving','撤销、备份、恢复','Undo, Backup and Recovery',
        'Ctrl+Z 撤销，Ctrl+Y 或 Ctrl+Shift+Z 重做；文字和结构操作共用历史。\n\n设置 → 偏好设置 → 保存，可调整自动保存、备份和崩溃恢复。\n未保存到个人路径的教程不会被自动保存覆盖；其未保存修改可以进入独立恢复记录。\n恢复记录不是正式保存。重要内容仍应主动 Ctrl+S。\n联机项目在本机暂停自动保存，由房主手动 Ctrl+S 确认存档；私人标签页仍按原设置保存。\n按住 F8 查看标题下方的联机信息，松手收起。\n只有当前选中的标签页累计编写时长；切换标签页、最小化或切换其他应用时，该文档暂停计时。保存时记录累计时间。\n文件菜单的“最近打开的文件”可重开练习，Ctrl+W 或标签页右侧 × 关闭当前文档。新建、打开文件会保留已有标签页。\n外部程序改动文件后，本软件会提示冲突，不会静默覆盖。',
        'Ctrl+Z undoes; Ctrl+Y or Ctrl+Shift+Z redoes. Text and structural changes share one history.\n\nSettings → Preferences → Save controls auto-save, backup and crash recovery.\nAn unsaved tutorial copy is never auto-saved over the original; unsaved edits can enter a separate recovery record.\nRecovery is not a formal save. Use Ctrl+S for important work.\nAutosave is paused locally for shared projects; the host confirms disk saves with Ctrl+S. Private tabs keep their autosave settings.\nHold F8 to view room status beneath the title; release to dismiss.\nOnly the selected tab accumulates editing time. Switching tabs, minimizing or using another app pauses that document. Time is recorded when saving.\nRecent Files reopens a practice copy; Ctrl+W or the tab’s × closes the current document. New and Open keep existing tabs.\nExternal changes produce a conflict prompt rather than a silent overwrite.')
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
        '六点手柄拖动；标题双击重命名。\n加号左键添加、右键删除。\nCtrl+S 保存；Ctrl+Z 撤销。\nF1 重新打开教程。',
        'Drag the handle; double-click a title to rename.\nLeft-click ＋ adds; right-click deletes.\nCtrl+S saves; Ctrl+Z undoes.\nF1 opens the tutorial.',expanded=False,color='#8DCBFF')
    validate(document)
    return document


if __name__=='__main__':
    root=Path(__file__).resolve().parents[1]
    for language in ('zh_CN','en'):
        path=root/'assets/tutorials'/f'tutorial.{language}.ofd'
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(serialize(make_tutorial(language)),encoding='utf-8')
        print(path.name)
