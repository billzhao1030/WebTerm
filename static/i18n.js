'use strict';

// 界面语言。代码里直接写中文，前面加个 t：t`前面还有 ${n} 行`。英文在下面的表里，钥匙就是中文原文，变量写成 {}。
// 英文要调换变量的次序或者分单复数，就写成函数。漏翻的句子会原样显示中文，tests/test_server.py 会挑出来。

const EN = {
  // 设置
  '外观': 'Appearance', '字体': 'Fonts', '终端': 'Terminal', '快捷键': 'Shortcuts',
  '语言': 'Language', '跟随浏览器': 'Match browser',
  '主题': 'Theme', '浅色': 'Light', '米色': 'Paper', '深色': 'Dark', '夜蓝': 'Night', '薄荷': 'Mint', '跟随系统': 'System',
  '强调色': 'Accent', '跟主题': 'From theme', '蓝': 'Blue', '紫': 'Purple', '玫红': 'Pink', '橙': 'Orange', '绿': 'Green',
  '疏密': 'Density', '宽松': 'Cozy', '紧凑': 'Compact', '卡片之间留多少空': 'Space between cards', '圆角': 'Corners',
  '英文字体': 'Latin font', '英文字体名': 'Latin font name', '填这台设备上装了的字体，比如 Cascadia Code': 'A font installed on this device, such as Cascadia Code',
  '中文字体': 'Chinese font', '中文字体名': 'Chinese font name', '填这台设备上装了的字体，比如 STKaiti': 'A font installed on this device, such as STKaiti',
  '楷体': 'Kai', '黑体（苹方）': 'Hei (PingFang)', '宋体': 'Song', 'Maple 圆体': 'Maple rounded', '自己填…': 'Custom…',
  '字号': 'Size', '粗细': 'Weight', '细': 'Light', '常规': 'Regular', '中等': 'Medium', '半粗': 'Semibold', '粗': 'Bold',
  '行距': 'Line height', ' 倍': '×', '连字': 'Ligatures', '把 => 和 != 画成一个符号，只在卡片里有': 'Draws => and != as one symbol, in cards only',
  '新终端开在': 'New terminals open in', '当前终端的目录': 'The current directory', '主目录': 'Home',
  '输出超过多少行折叠': 'Fold output longer than', '不折叠': 'Never fold',
  '关闭后几秒内可撤销': 'Time to undo a close', '立刻结束': 'End at once', '5 秒': '5 s', '15 秒': '15 s', '30 秒': '30 s',
  '光标': 'Cursor', '方块': 'Block', '竖线': 'Bar', '下划线': 'Underline', '光标闪烁': 'Blinking cursor',
  '用在 Claude Code 这种占满屏幕的程序里，程序自己也可能改它': 'For full-screen programs such as Claude Code, which may override it',
  '这台设备上没找到这款字体，检查一下名字。': 'This font was not found on this device. Check the name.',
  '这台设备的浏览器里没有它，现在显示的是 {}。在 Mac 上可以从 developer.apple.com/fonts 装一份。': 'This browser does not have it, so you are seeing {}. On a Mac you can install it from developer.apple.com/fonts.',
  '~/项目 $ python train.py --epochs 10\n正在加载模型，已完成 83%（耗时 1.2 秒）\n0O 1lI {} [] => != 永和九年，岁在癸丑': '~/project $ python train.py --epochs 10\nLoading model, 83% done (1.2 s)\n0O 1lI {} [] => != 永和九年，岁在癸丑',
  '这一页恢复默认': 'Reset this page',

  // 设置 · 快捷键
  '点一下右边的键，再按下你想要的组合。Esc 取消。设过的组合终端里的程序就收不到了。': 'Click a shortcut, then press the keys you want. Esc cancels. Programs in the terminal no longer receive the keys you set here.',
  '新建终端': 'New terminal', '在右边新建': 'New terminal to the right', '在下面新建': 'New terminal below', '关闭当前终端': 'Close terminal', '给当前终端改名': 'Rename terminal',
  '切到第 1–9 个': 'Go to terminal 1–9', '下一个终端': 'Next terminal', '上一个终端': 'Previous terminal',
  '状态栏': 'Status bar', '原样': 'As it is', '跟主题': 'Match theme', '糖果': 'Candy', '星空': 'Starry night', '草地': 'Meadow', '小动物': 'Pet', '不要': 'None', '小猫': 'Cat', '柴犬': 'Shiba', '小鸭': 'Duck', '小恐龙': 'Dino', 'Bubu 和 Dudu': 'Bubu and Dudu', '栏有多高': 'Height of the bar', '跑多快': 'Running speed', '用在哪': 'Where it shows', '只有状态栏': 'Only the bar', '终端四周': 'Around the terminal', '整个网站': 'The whole site', '整个主题有多浓': 'Theme strength', '终端里面有多浓': 'Inside the terminal', '0 是不染色，100 和四周一样': '0 leaves it as it is, 100 matches the frame around it', '最上面那一栏': 'Top bar', '都放上': 'All of them', '都不要': 'None of them', '排整齐': 'Line them up', '最上面的多大': 'Top bar size', '小': 'Small', '中': 'Medium', '大': 'Large', '越大，最上面那一栏就越高，终端少一两行': 'Larger ones make the top bar taller and take a line or two from the terminal', '点一下放上去，再点一下拿掉。放好以后，在最上面按住它左右拖，想放哪就放哪。': 'Click one to add it, click again to take it off. Then drag it left or right in the top bar to where you want it.', '{}。按住左右拖，换个位置': '{}. Drag left or right to move it', 'Bubu 敲键盘': 'Bubu typing', 'Dudu 敲键盘': 'Dudu typing', '亲亲': 'Kiss', '啃竹子': 'Eating bamboo', '喝奶茶': 'Milk tea', '吃饼干': 'Cookie', '趴着偷看': 'Peeking', '抱着爱心': 'Holding a heart', '戴帽子和围巾': 'Hat and scarf', '一起睡': 'Asleep together', '打字时它也敲': 'Types along with you', '谁来敲': 'Who types', '两只一起': 'Both', '只有一只敲的时候，另一只先走开，你停手了再回来': 'When only one types, the other steps out and comes back once you stop', '花纹有多浓': 'Pattern strength',
  'tmux 里切到几号窗口，没有就新建': 'Go to that tmux window, or add it', 'tmux 里下一个窗口': 'Next tmux window', 'tmux 里上一个窗口': 'Previous tmux window', '新建一个窗口': 'Add a window', '{} 切到那个号的窗口，下一个还没有的号就新建。{} 和 {} 挨个换。': '{} goes to the window with that number, and adds it if it is the next one free. {} and {} step through them.', '没有 {} 号窗口。想新建的话，下一个是 {} 号。': 'There is no window {}. The next one to add is {}.', '数字': 'number',
  '一行': 'One row', '高一点': 'Taller', '很高': 'Tall',
  '爱心': 'Hearts', '奶茶': 'Milk tea', '竹林': 'Bamboo grove', '野餐': 'Picnic', '自己配': 'Your own', '左边的颜色': 'Colour on the left', '右边的颜色': 'Colour on the right', '当前窗口的颜色': 'Colour of the current window',
  '花纹': 'Pattern', '爪印': 'Paws', '竹子': 'Bamboo', '格子': 'Checks', '圆点': 'Dots', '星星': 'Stars', '显示会话的名字': 'Show the session name', '显示右边的标题': 'Show the title on the right', '显示时间': 'Show the clock',
  '多大': 'Size', '正好': 'Fits the bar', '大一点': 'Bigger', '很大': 'Big', '大的会高出状态栏，挡住上面一点点字': 'A bigger one stands above the bar and covers a little of the text there',
  '你自己的 tmux 会话底下那一条。只在 WebTerm 里换样子，不改你的 tmux 设置。你在 tmux.conf 里自己改过它的话，照你的来。': 'The line at the bottom of your own tmux sessions. It only looks different in WebTerm; your tmux settings stay as they are. If you changed it in tmux.conf, your version is shown.',
  '终端在忙它就跑，忙完了跳一跳，安静了就睡觉。点它一下试试。': 'It runs while the terminal is busy, hops when the work is done, and sleeps when all is quiet. Try clicking it.',
  '摸一下': 'Pet it', '改一下状态栏': 'Restyle the status bar',
  'tmux 里加一格，自动等分': 'Add a tmux pane, evenly', 'tmux 里关掉这一格，自动等分': 'Close this tmux pane, evenly', 'tmux 里的格子全部等分': 'Make tmux panes even',
  '在右边加一格': 'Add a pane to the right', '关掉正用着的这一格': 'Close the pane in use', '全部等分': 'Make all panes even',
  '先点左边列表最下面，接上你自己的一个 tmux 会话': 'First attach one of your own tmux sessions, at the end of the sidebar',
  '这是这个窗口的最后一格': 'This is the last pane of the window', '关掉这一格，这个 tmux 窗口也会一起关掉。': 'Closing it closes this tmux window too.', '关掉这一格，它就会停下来。': 'Closing the pane stops it.', '关掉': 'Close',
  '左右并排': 'Side by side', '上下并排': 'Stacked', '铺成网格': 'Grid', '合成一组标签': 'One group of tabs',
  '收起或展开侧栏': 'Collapse or expand sidebar', '打开或关掉文件栏': 'Show or hide files', '卡片和原样显示切换': 'Switch between cards and raw view',
  '清屏': 'Clear', '字大一点': 'Larger text', '字小一点': 'Smaller text', '打开设置': 'Open settings', '空格': 'Space', '回车': 'Enter',
  '按下新的快捷键…': 'Press new keys…', '没设': 'Not set', '去掉': 'Remove', '恢复默认': 'Reset', '全部恢复默认': 'Reset all',
  '「{}」原来用的是 {}，现在空出来了': (label, chord) => `${chord} was used by “${label}”, which now has no shortcut`,
  '这个要带一个数字键，比如 {}': 'This one needs a number key, such as {}',
  '要带上 ⌃ ⌥ ⌘，或者用 F1–F12，不然没法打字了': 'Include ⌃, ⌥ or ⌘, or use F1–F12, so that you can still type',
  '要带上 Ctrl 或 Alt，或者用 F1–F12，不然没法打字了': 'Include Ctrl or Alt, or use F1–F12, so that you can still type',

  // 设置 · 访问
  '访问': 'Access', '正在读取…': 'Loading…', '别的设备': 'Other devices', '打开的地址': 'Addresses', '密码': 'Password',
  '现在只有这台电脑自己能打开，不用密码。想从别的设备或 Tailscale 打开，在装了 WebTerm 的电脑上运行 ./autostart.sh on --lan。': 'Only this computer can open it now, without a password. To open it from other devices or over Tailscale, run ./autostart.sh on --lan on the computer with WebTerm.',
  '在别的设备的浏览器里打开。https 的证书是自己签的，第一次会有警告，选择继续就行。': 'Open one in a browser on another device. The certificate for https is self-signed, so the browser warns you the first time. Choose to continue.',
  'Tailscale，不用密码': 'Tailscale, no password',
  '只有你自己 Tailscale 里的设备能打开。想从局域网也能打开，在装了 WebTerm 的电脑上运行 ./autostart.sh on --lan。': 'Only devices in your own Tailscale can open it. To open it from the local network too, run ./autostart.sh on --lan on the computer with WebTerm.',
  '旧密码': 'Current password', '新密码': 'New password', '再输一次': 'New password again', '改密码': 'Change password', '随机生成一个': 'Generate one',
  '新密码至少 {} 个字符': 'Use at least {} characters', '两次输的新密码不一样': 'The new passwords do not match',
  '密码改好了。别的设备要用新密码重新登录': 'Password changed. Other devices have to log in again with the new one',
  '在这台电脑上改，不用输旧密码。改完以后，别的设备都要用新密码重新登录。': 'On this computer you do not need the current password. Afterwards, every other device has to log in again with the new one.',
  '改完以后，别的设备都要用新密码重新登录，这一台不用。': 'Afterwards, every other device has to log in again with the new one. This one stays logged in.',
  '没有设密码：能连到这台电脑的设备都能进来。': 'There is no password: any device that can reach this computer can get in.',
  '密码由 Port Board 统一管理，去那边改。': 'The password is managed by Port Board. Change it there.',

  // 设置 · App
  '现在连着 {}': 'Connected to {}', '换一台电脑…': 'Switch computer…', '现在就是 App 窗口。': 'You are using the app window.',
  'Mac、Windows、Linux 都有安装包：': 'Installers for Mac, Windows and Linux: ', '去下载': 'Download',
  '不想下载，也可以让浏览器把这个网页装成 App，有自己的图标和窗口：': 'Or let your browser install this page as an app, with its own icon and window:',
  '点屏幕顶上菜单栏的「文件」': 'Open the File menu at the top of the screen', '选「添加到程序坞」，点「添加」': 'Choose Add to Dock, then click Add',
  '点浏览器右上角的 ⋮ 菜单': 'Open the ⋮ menu at the top right of the browser', '选「投放、保存和分享」': 'Choose Cast, save, and share',
  '选「将网页安装为应用」；没有这一项就选「创建快捷方式」，勾上「在窗口中打开」': 'Choose Install page as app. If it is missing, choose Create shortcut and tick Open as window',
  '下载的那个 App 里，⌘T、⌘W 这类平时被浏览器占着的键也能用。': 'The downloaded app can also use keys that browsers keep for themselves, such as ⌘T and ⌘W.',

  // 侧栏和标签
  '排列': 'Arrange', '文件': 'Files', '设置': 'Settings', '展开侧栏': 'Expand sidebar', '收起侧栏': 'Collapse sidebar', '看文件夹里有什么': 'Browse folders',
  '左右并排、上下并排、网格': 'Side by side, stacked or grid',
  '双击改名': 'Double-click to rename', '改名': 'Rename', '更多': 'More', '关闭': 'Close',
  '关闭标签（这是你自己 tmux 里的，会继续跑）': 'Close tab (your own tmux session keeps running)', '关闭并结束这个终端': 'Close and end this terminal',
  '在右边新建一个终端': 'New terminal to the right', '在下面新建一个终端': 'New terminal below',
  '点左边的「新建终端」开一个。\n关掉浏览器它也一直在，点 × 才会结束。': 'Click New terminal on the left to open one.\nIt keeps running when you close the browser and ends when you click ×.',
  '刚开': 'Opened just now', '开了 {} 分钟': 'Opened {} min ago', '开了 {} 小时': 'Opened {} h ago', '开了 {} 天': (n) => `Opened ${n} ${n === 1 ? 'day' : 'days'} ago`,
  '已经不在了': 'Gone', '{} 在跑': '{} running', '后台': 'background', '{} 个窗口': '{} windows', '你自己的 tmux 会话': 'Your tmux sessions',
  '切到它': 'Go to it', '打开': 'Open', '接上（attach）': 'Attach', '关掉标签，留在后台': 'Close tab, keep running', '断开（detach），它继续跑': 'Detach, keep running',
  '复制 attach 命令': 'Copy attach command', '结束': 'End', '删除这个 tmux 会话': 'Delete tmux session', '删除': 'Delete',
  'tmux 的名字里有些字不能用，改成了「{}」': 'tmux cannot use some of those characters, so the name is now “{}”',

  // 提醒
  
  '{} 跑完了，用了 {}': '{} finished in {}', '{} 停下来了，在等你': '{} is waiting for you', '{}：{}': '{}: {}', '跑完了 · {}': 'Finished · {}', '在等你': 'Waiting for you', '去看看': 'Show', '允许桌面通知': 'Allow desktop notifications',
  '现在这个网址是 http，浏览器不给弹桌面通知，只在侧栏和标题上标出来。用 https 网址或者桌面 App 就能弹。': 'This address is http, so the browser does not allow desktop notifications. You still see marks in the sidebar and title. Use the https address or the desktop app to get them.',
  '桌面通知被浏览器关掉了，要在网址左边的图标里打开。': 'The browser is blocking notifications. Allow them from the icon next to the address.', '这个 App 版本旧了，装一次新版就能弹桌面通知。': 'This version of the app is too old for desktop notifications. Install the new one to get them.',
  '桌面通知已经打开。': 'Desktop notifications are on.',

  // 搜索
  '搜索输出': 'Search output', '{} 处': (n) => `${n} ${n === 1 ? 'match' : 'matches'}`, '没找到': 'No matches', '往上找 Enter': 'Older (Enter)', '往下找 Shift+Enter': 'Newer (Shift+Enter)',

  // 上传
  '松手就传到 {}': 'Drop to upload to {}', '文件夹不能直接传，先打包成一个文件再拖': 'Folders cannot be uploaded. Pack them into one file first', '传到一半断了': 'The upload was cut off',
  '上一批还没传完，稍等': 'The previous upload is still running', '正在传 {} · {}%': 'Uploading {} · {}%', '已取消': 'Cancelled',
  '{} 个文件传到了 {}': '{} files uploaded to {}', '{} 传到了 {}': '{} uploaded to {}', '上传文件到终端所在的文件夹': 'Upload files to the terminal’s folder',

  // 手机
  '终端列表': 'Terminals',

  // 排列
  '先多开几个终端，再来排列': 'Open more terminals first, then arrange them',
  '也可以直接拖：把标签，或者左边列表里的终端，拖到另一个终端的左、右、上、下边缘再松手，就停在那一边；拖到中间就合成一组。中间的分隔线能拖着调大小。':
    'You can also drag a tab, or a terminal from the sidebar, to any edge of another terminal. Drop it in the middle to group them. Drag the dividers to resize.',

  // 关闭和结束
  '「{}」还在跑': '“{}” is still running', '关掉这个终端，它就会停下来。': 'Closing this terminal stops it.',
  '结束它': 'End it', '留在后台继续跑': 'Keep it in the background', '取消': 'Cancel',
  '它在后台继续跑，点左边列表里的名字就能再打开': 'It keeps running in the background. Click its name in the sidebar to open it again',
  '终端已关闭': 'Terminal closed', '撤销': 'Undo',
  '「{}」还在跑，会一起停掉。': '“{}” is still running and will be stopped. ', '里面有 {} 个窗口。': 'It has {} windows. ',
  '结束「{}」？': 'End “{}”?', '结束这个终端？': 'End this terminal?', '它现在在后台，结束以后找不回来。': 'It is running in the background. You cannot get it back.',
  '删除 tmux 会话「{}」？': 'Delete tmux session “{}”?', '{}删掉以后找不回来。': '{}You cannot get it back.',

  // 卡片和输入框
  '{} 秒': '{} s', '{} 分 {} 秒': '{} min {} s', '{} 小时 {} 分': '{} h {} min',
  '复制输出': 'Copy output', '把这条命令的输出复制走': 'Copy the output of this command', '再来一次': 'Run again', '把这条命令放进输入框': 'Put this command in the input box',
  '已停止': 'Stopped', '失败，退出码 {}': 'Failed, exit code {}', '前面还有 {} 行，全部展开': (n) => `Show ${n} more ${n === 1 ? 'line' : 'lines'} above`,
  '（输出太快，中间跳过了一段）': '(output was too fast, some of it was skipped)',
  '输入命令，回车运行': 'Type a command and press Enter', '命令': 'Command', '停止': 'Stop', '相当于按 Ctrl+C': 'Same as Ctrl+C',
  '回到卡片': 'Back to cards', '原样显示': 'Raw view', '显示传统终端的画面': 'Show the classic terminal screen',
  '正在运行': 'Running', '按键会直接发给它': 'keys go straight to it', '还没连上，稍等': 'Not connected yet, one moment',

  // 连接和复制
  '连不上 WebTerm 服务': 'Cannot reach the WebTerm server', '正在连接…': 'Connecting…', '连接断了，正在重连…': 'Connection lost, reconnecting…',
  '已经从这个终端断开，它还在后台跑。\n按 Enter 或点一下重新接上': 'Detached. It is still running in the background.\nPress Enter or click to attach again',
  '这个终端已经不在了（电脑重启过，或者在别处结束了）': 'This terminal is gone (the computer restarted, or it was ended elsewhere)', '重新打开': 'Reopen',
  '已复制 {} 个字': (n) => `Copied ${n} ${n === 1 ? 'character' : 'characters'}`, '浏览器拦住了自动复制': 'The browser blocked copying', '点一下复制': 'Click to copy',
  '不认识的面板类型 {}': 'Unknown panel type {}', '上次的布局读不出来，从空白开始': 'The last layout could not be read, so this is a fresh start',

  // 文件栏
  '还有 {} 项没列出来': '{} more not listed', '{} 项': (n) => `${n} ${n === 1 ? 'item' : 'items'}`, '空': 'empty', '这是一个链接': 'This is a link',
  '打开一个终端，这里就显示它所在的文件夹。': 'Open a terminal to see its folder here.', '这个文件夹是空的': 'This folder is empty',
  '下载': 'Download', '打包下载': 'Download as .tar.gz', '下载不了：没有权限，或者已经不在了': 'Cannot download: no permission, or it is no longer there', '正在打包「{}」，边打包边下载': 'Packing “{}” while it downloads',
  '删除「{}」？': 'Delete “{}”?', '会移到系统的回收站。': 'It goes to the system trash.',
  '删除文件夹「{}」？': 'Delete the folder “{}”?', '里面的东西也一起删，会移到系统的回收站。': 'Everything inside goes with it to the system trash.',

  // 常用命令
  '常用命令': 'Saved commands', '存进常用命令': 'Save this command', '存进常用命令了': 'Saved', '常用命令里已经有它了': 'Already saved', '起个名字': 'Name it', '先点一个终端': 'Click a terminal first',
  '把输入框里的存下来': 'Save what is in the input box', '管理常用命令…': 'Manage saved commands…', '还没有常用命令，加一条…': 'No saved commands yet. Add one…',
  '名字，可以不填': 'Name (optional)', '往上挪': 'Move up', '加一条': 'Add',
  '点终端右上角的星星，或者按 {}，选一条就填进去，回车才运行。卡片上的星星能把那条命令存进来。所有设备共用。': 'Click the star at the top right of a terminal, or press {}, and pick one to fill it in. It runs only when you press Enter. The star on a card saves its command. All devices share this list.',

  // 改文件
  '编辑': 'Edit', '存': 'Save', '存好了': 'Saved', '完成': 'Done', '「{}」还没存': '“{}” is not saved', '不存的话，刚才改的就没了。': 'Your changes will be lost if you do not save them.', '不要了': 'Discard',
  '「{}」在别处改过了': '“{}” was changed elsewhere', '你打开它以后，别的程序又改了它。': 'Another program changed it after you opened it.', '用我的盖掉': 'Overwrite with mine', '看新的，不要我的': 'Discard mine and reload',

  // 快满了、显卡停了
  '快满时提醒': 'Warn when nearly full', '内存、显存、磁盘，用到下面这么多就说一声': 'Memory, VRAM and disk, once they reach the level below', '多少算快满': 'Nearly full at',
  '显卡停下来时提醒': 'Tell me when the GPU stops', '忙了 10 分钟以上，又停了 3 分钟左右。训练跑完、出错、卡住都会这样。': 'After over 10 busy minutes and about 3 idle ones. Training that finishes, fails or hangs all look like this.',
  '{}快满了': '{} is nearly full', '已经用到 {}%': '{}% used', '显卡停下来了': 'The GPU stopped',
  '忙了 {}，现在不动了，程序还占着显存。可能卡住了，也可能在等别的': 'It was busy for {} and is now idle. The program still holds VRAM, so it may be stuck or waiting', '忙了 {}，现在程序已经退出': 'It was busy for {}. The program has exited',

  // 重启以后
  '电脑重启，中断了': 'Interrupted by a restart', '电脑重启过，上面是之前的': 'The computer restarted. Everything above is from before.', '重启前在跑 {}': 'Was running {}',

  // 白板
  '白板': 'Notes', '新白板': 'New note', '新建白板': 'New note', '打开白板，再按回到终端': 'Open notes, press again for the terminal', '白板：先写好，再填进终端': 'Notes: write it here first, then send it to a terminal',
  '搜索白板': 'Search notes', '白板列表': 'All notes', '全部白板': 'All notes', '最近删除': 'Recently deleted', '还没有白板': 'No notes yet', '这里是空的。删掉的会在这里留 30 天。': 'Nothing here. Deleted notes stay for 30 days.',
  '先在这里写好，再填进终端': 'Write it here first, then send it to a terminal', '把这一行填进「{}」': 'Send this line to “{}”', '把选中的填进「{}」': 'Send the selection to “{}”', '先开一个终端': 'Open a terminal first',
  '只是填进去，回车才运行。{} + 回车也行': 'It is only filled in and runs when you press Enter. {} + Enter does the same', '这一行是空的': 'This line is empty',
  '置顶': 'Pin', '取消置顶': 'Unpin', '移到文件夹': 'Move to folder', '移到文件夹…': 'Move to folder…', '新文件夹…': 'New folder…', '文件夹叫什么？': 'Folder name', '好': 'OK', '复制全部': 'Copy all',
  '从「{}」里拿出来': 'Take out of “{}”', '给「{}」改名…': 'Rename “{}”…', '去掉「{}」，里面的留着': 'Remove “{}” and keep its notes',
  '恢复': 'Restore', '恢复了': 'Restored', '彻底删除': 'Delete for good', '全部彻底删除…': 'Delete all for good…', '彻底删除「{}」？': 'Delete “{}” for good?', '彻底删除这 {} 条？': 'Delete these {} notes for good?', '删掉以后找不回来。': 'You cannot get it back.',
  '删掉了，30 天内能在「最近删除」里找到': 'Deleted. It stays in Recently deleted for 30 days', '别的设备也改了这条，两份都留着': 'This note was also changed on another device. Both versions are kept', '还没存上：{}': 'Not saved yet: {}',

  // 帮助
  '帮助': 'Help', '复制': 'Copy', '帮助：这是什么，怎么用': 'Help: what this is and how to use it',
  'WebTerm 让你在浏览器或 App 里用一台 Linux 或 Mac 电脑的终端。命令都在那台电脑上跑，断网、关掉网页、合上笔记本都不会停，换一台设备打开还是这些终端。': 'WebTerm lets you use the terminals of a Linux computer or a Mac from a browser or the app. Commands run on that computer. They keep going when the network drops, the page is closed or your laptop sleeps, and you find the same terminals on any device.',
  '在别的设备上打开': 'Open on another device', '浏览器里打开它，或者填进 App。那台设备要能连到这台电脑，比如在同一个网络，或者同一个 Tailscale 里。': 'Open it in a browser or enter it in the app. The device must be able to reach this computer, for example on the same network or the same Tailscale.',
  '这个地址只有这台电脑自己能打开。想在别的设备上用，就在装了 WebTerm 的电脑上运行 ./autostart.sh on --lan，它会列出能用的地址。': 'Only this computer can open this address. To use other devices, run ./autostart.sh on --lan on the computer where WebTerm is installed. It lists the addresses that work.',
  '运行命令': 'Run commands', '在底下打字，回车运行，Shift+回车换行，Tab 补全，↑ 翻以前的。每条命令一张卡片，鼠标移上去能复制输出、再跑一次。': 'Type at the bottom and press Enter. Shift+Enter starts a new line, Tab completes, and ↑ goes through earlier commands. Each command gets a card. Point at it to copy its output or run it again.',
  '离开和结束': 'Leave or end', '想离开就直接关掉网页，终端还在跑。点标签上的 × 才是结束那个终端，几秒内可以撤销。': 'To leave, just close the page. Terminals keep running. The × on a tab ends that terminal, and you can undo it for a few seconds.',
  '多个终端': 'Several terminals', '{} 新建。把标签拖到另一个终端的边上，就并排；拖到中间，合成一组。双击名字改名。': '{} opens a new one. Drag a tab to the edge of another terminal to put them side by side, or to the middle to group them. Double-click a name to change it.',
  '{} 打开。先在里面写好，再用 {}+回车填进终端。自动保存，所有设备共用。': '{} opens them. Write there first, then press {}+Enter to send a line to the terminal. Notes save themselves and are shared by all devices.',
  '{} 打开。点文件能看、能改，右键能下载、删除。把文件拖到终端上就是上传。': '{} opens the panel. Click a file to view or edit it, or right-click to download or delete it. Drop a file on a terminal to upload it.',
  '{} 或者右上角的星星，选一条就填进去。卡片上的星星能把那条命令存下来。': 'Press {} or click the star at the top right, then pick one to fill it in. The star on a card saves that command.',
  '复制粘贴': 'Copy and paste', '卡片里直接选字复制。占满屏幕的程序里，拖着选好，松手就复制了；程序自己占着鼠标的话，按住 {} 拖着选，再按 {}。': 'Select text in a card and copy it. In full-screen programs, drag over the text and it is copied when you let go. If the program uses the mouse itself, hold {} while you drag, then press {}.',
  '提醒和监控': 'Notices and monitor', '长命令跑完、Claude Code 在等你，侧栏上会标一个橙点。点侧栏底下的 CPU、内存数字，打开系统监控。': 'An orange dot in the sidebar means a long command ended or Claude Code waits for you. Click the CPU and memory numbers at the bottom of the sidebar for the system monitor.',
  '你自己的 tmux': 'Your own tmux', '用命令行开的 tmux 会话列在侧栏最下面，点一下就接上，关掉标签不会结束它。标签右边的三个按钮：加一格、关掉一格、全部等分。分栏的线能用鼠标拖。': 'Sessions you started from the command line are at the end of the sidebar. Click one to attach. Closing its tab does not end it. The three buttons to the right of the tabs add a pane, close a pane, and make all panes even. You can also drag the borders.',
  '完整的使用手册': 'Full user guide', '遇到问题，去 GitHub 上说': 'Report a problem on GitHub',

  // 系统监控
  '系统监控': 'System monitor', '打开系统监控': 'Open system monitor', '侧栏底下显示负载': 'Load at the bottom of the sidebar', 'CPU、内存和显卡用了多少。点它就打开系统监控。': 'CPU, memory and GPU use. Click it to open the system monitor.',
  '{} 天 {} 小时': '{} d {} h', '{} 小时 {} 分钟': '{} h {} min', '开机 {}': 'Up {}', '{} 线程': '{} threads', '10 分钟前': '10 minutes ago', '现在': 'Now',
  '内存': 'Memory', '显存': 'VRAM', '显存 {}': 'VRAM {}', '风扇 {}%': 'Fan {}%', '每秒刷新': 'Live', '连不上，正在重试': 'Connection lost, retrying',
  '每个核心': 'Cores', '核心 {}：{}': 'Core {}: {}', '1、5、15 分钟负载 {}': 'Load over 1, 5, 15 min: {}', '内存已用': 'Memory used', '文件缓存': 'File cache', '交换区': 'Swap',
  '网络': 'Network', '下行': 'Down', '上行': 'Up', '磁盘': 'Disks', '用了 {}（{}），剩 {}': '{} used ({}), {} free',
  '进程': 'Process', '用户': 'User', '按 CPU': 'By CPU', '按内存': 'By memory', '100% 是占满一个核心': '100% is one full core', '占着显存的进程': 'Using VRAM', '用来': 'For', '计算': 'Compute', '画图': 'Graphics',

  // 后来加的设置
  '白天用': 'By day', '晚上用': 'By night', '自己挑': 'Custom', '挑一个颜色': 'Pick a colour',
  '侧栏第二行': 'Second line in the sidebar', '最近的命令': 'Last command', '所在的文件夹': 'Folder',
  '固定的文件夹': 'A fixed folder', '哪个文件夹': 'Which folder', '比如 ~/Desktop/Projects。找不到的话就开在主目录。': 'Such as ~/Desktop/Projects. If it does not exist, terminals start in the home directory.',
  '卡片上显示时间': 'Show times on cards', '每条命令是几点开始跑的': 'When each command started',
  '选中就复制': 'Copy on select', '用鼠标选好文字，松手就复制了，不用再按 Ctrl+C': 'Selecting text with the mouse copies it, with no need for Ctrl+C',
  '名字以点开头的，比如 .config。文件栏右上角的眼睛也能开关。': 'Names that start with a dot, such as .config. The eye at the top right of the file panel does the same.',
  '排序': 'Sort', '按名字': 'By name', '最近改过的在前': 'Newest first', '大的在前': 'Largest first', '文件夹排在前面': 'Folders first',
  '删除前先问': 'Ask before deleting', '关掉就直接删。几秒内还能撤销，东西在系统的回收站里。': 'Off means things are deleted at once. You can still undo for a few seconds, and they stay in the system trash.',
  '提醒': 'Notices', '提醒我': 'Notify me', '在侧栏标一个橙点，标题上写个数。你正看着的那个终端不提醒。': 'An orange dot in the sidebar and a count in the title. Not for the terminal you are looking at.',
  '什么时候': 'When', '都提醒': 'Both', '只在 Claude Code、Codex 等我时': 'Only when Claude Code or Codex waits', '只在命令跑完时': 'Only when a command finishes',
  '命令跑了多久才算': 'Commands longer than', '10 秒': '10 seconds', '1 分钟': '1 minute', '5 分钟': '5 minutes',
  '响一声': 'Play a sound', 'http 网址弹不了桌面通知，但是能响。': 'Works on http addresses too, where desktop notifications do not.',
  '总在最前面': 'Always on top', '别的窗口盖不住它': 'Other windows cannot cover it', '开机自动打开': 'Open at login',
  '设备之间': 'Between devices', '把这台的设置存成公用的': 'Share these settings', '用公用的设置': 'Use the shared settings',
  '每台设备各记各的设置。想让几台一样，就在一台上存，在别的上面用。语言和快捷键除外。': 'Each device keeps its own settings. To make them match, share them on one device and use them on the others. Language and shortcuts are not included.',
  '存好了。在别的设备上打开这一页，点「用公用的设置」': 'Saved. Open this page on another device and click “Use the shared settings”',
  '还没有存过公用的设置': 'No settings have been shared yet', '换成公用的设置了': 'Now using the shared settings',

  '新文件夹的名字': 'New folder name', '在里面新建文件夹': 'New folder inside', '在终端所在的文件夹里新建文件夹': "New folder in the terminal's folder", '把路径填进终端': 'Put the path in the terminal',
  '「{}」移到了回收站': 'Moved “{}” to the trash', '终端正在这个文件夹里，先 cd 到别处再删': 'The terminal is in this folder. cd somewhere else before deleting it.',
  '建好了。名字以点开头，点右上角的眼睛才看得见': 'Created. The name starts with a dot, so click the eye at the top right to see it',
  '进入': 'Enter', '在终端里 cd 到这里': 'cd here in the terminal', '填入': 'Insert', '把路径填进终端的输入框': 'Put the path in the input box',
  '剩下的文件夹里东西太多，点名字单独展开': 'The remaining folders are very large. Click one to expand it', '已经全部展开了': 'Everything is expanded',
  '终端里有程序在跑，等它结束再进': 'A program is running in the terminal. Wait for it to finish',
  '（空文件）': '(empty file)', '这个文件不是文字或图片，这里看不了。': 'This file is neither text nor an image, so it cannot be shown here.', '文件太大，只显示了前 512 KB。': 'Large file, showing the first 512 KB only.',
  '复制路径': 'Copy path', '关闭 Esc': 'Close (Esc)', '显示点开头的隐藏文件': 'Show hidden files', '不显示点开头的隐藏文件': 'Hide hidden files', '显示隐藏文件': 'Show hidden files',
  '回到终端现在的文件夹': 'Back to the terminal’s folder',
  '全部再展开一层': 'Expand one more level', '全部收起': 'Collapse all', '关掉这一栏': 'Close this panel',
};

// 'auto'、'zh' 或 'en'。存过设置却没有 lang 的，是从只有中文的旧版升上来的，照旧
const langSetting = (() => {
  try {
    const saved = JSON.parse(localStorage.getItem('prefs'));
    return ['auto', 'zh', 'en'].includes(saved?.lang) ? saved.lang : saved ? 'zh' : 'auto';
  } catch { return 'auto'; }
})();
const LANG = langSetting === 'auto' ? (/^zh\b/i.test(navigator.language) ? 'zh' : 'en') : langSetting;
document.documentElement.lang = LANG === 'zh' ? 'zh-CN' : 'en';

function t(parts, ...values) {
  const text = (LANG === 'en' && EN[parts.join('{}')]) || parts;
  if (typeof text === 'function') return text(...values);
  const pieces = typeof text !== 'string' ? text : values.length ? text.split('{}') : [text];
  return String.raw({ raw: pieces }, ...values);
}
