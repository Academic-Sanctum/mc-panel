"""补充 OpenAPI 本身没有的中文用途、操作顺序和特殊响应。路径和字段均由应用生成。"""

GROUPS = {
    "system": "仪表盘", "servers": "服务器实例", "server-files": "实例文件", "uploads": "分片上传与整包迁移",
    "groups": "互联组", "proxy": "代理网络", "plugins": "插件管理", "configs": "插件配置",
    "mods": "模组管理", "modconfigs": "模组配置", "archives": "世界存档", "prime-backup": "Prime Backup",
    "litematica": "投影管理", "chat": "聊天室", "players": "玩家管理", "tools": "超平坦世界",
    "jobs": "后台任务", "users": "用户管理", "settings": "系统设置", "auth": "账号与登录", "admin-api": "管理 API",
}

TITLES = {
    "health": "检查服务状态", "bootstrap": "查询初始化和注册状态", "setup": "创建首个所有者",
    "login": "账号登录", "register": "注册账号", "logout": "注销该账号的所有登录会话",
    "auth.status": "检查身份", "me": "读取当前用户", "verify_request": "生成玩家绑定验证码",
    "verify_cancel": "取消玩家绑定请求", "change_password": "修改登录密码",
    "overview": "查看概览", "proxy_secret": "读取 Velocity 转发密钥",
    "proxy_wiring_status": "检查子服接线状态", "wire_proxy": "配置代理与子服转发",
    "configure_join_motd": "配置进服欢迎消息", "list_custom_backends": "列出外部子服",
    "add_custom_backend": "添加外部子服", "delete_custom_backend": "移除外部子服",
    "suggest_port": "推荐空闲端口", "list_servers": "列出实例和运行状态", "create_server": "创建实例",
    "reorder_servers": "调整实例顺序", "get_versions": "列出游戏版本", "get_loaders": "列出核心和加载器版本",
    "java_info": "检查 Java 版本要求", "preview_start_command": "预览启动命令",
    "update_server": "修改实例配置", "delete_server": "删除实例和文件",
    "get_rcon": "读取 RCON 配置", "set_rcon": "设置 RCON", "get_properties": "读取 server.properties",
    "update_properties": "修改 server.properties", "get_velocity_config": "读取 Velocity 配置",
    "update_velocity_config": "修改 Velocity 配置", "reinstall_server": "重装核心",
    "cancel_install": "取消安装", "start_server": "启动实例", "stop_server": "停止实例",
    "force_stop_server": "强制停止实例", "console_ws": "实时控制台与指令",
    "runtime_status": "查询托管服务状态", "runtime_start": "启动托管服务", "runtime_stop": "停止托管服务",
    "get_settings": "读取系统设置", "update_settings": "修改系统设置", "test_onebot_private": "测试 QQ 私聊",
    "reload_changed": "重载有变动的插件", "reload_plugin": "重载指定插件", "get_catalogue": "读取插件目录",
    "list_installed": "列出已安装文件", "copy_to": "复制到其他实例", "switch_plugin": "启用或禁用插件",
    "delete_plugin": "删除实例插件", "upload_plugin": "上传插件到实例", "list_library": "列出中央库文件",
    "upload_library": "上传到中央库", "delete_library": "删除中央库文件", "install_from_library": "从中央库安装",
    "replace_library": "替换中央库文件", "install_plugin": "从插件目录在线安装",
    "check_reinstall": "检查兼容性并创建重装计划", "reinstall_mods": "执行模组重装计划",
    "installed_mod_versions": "查询已安装模组的兼容版本", "change_installed_mod_version": "更换已安装模组的版本",
    "switch_mod": "启用或禁用模组", "delete_mod": "删除实例模组", "upload_mod": "上传模组到实例",
    "search_mods": "搜索 Modrinth 模组", "mod_versions": "列出模组版本", "install_mod": "在线安装模组",
    "get_job": "查询任务进度与结果", "list_archives": "列出世界存档", "archive_versions": "列出存档版本",
    "create_from_server": "从实例创建存档", "upload_archive": "上传存档", "update_archive": "修改存档信息",
    "delete_archive": "删除存档", "download_archive": "下载存档", "restore_archive": "将存档恢复到实例",
    "superflat_apply": "生成超平坦世界", "list_users": "列出用户", "create_user": "新建用户",
    "update_user": "修改用户资料、角色或密码", "delete_user": "删除用户", "transfer_owner": "转让面板所有权",
    "list_groups": "列出互联组", "create_group": "创建互联组", "update_group": "修改互联组和 QQ 绑定",
    "delete_group": "删除互联组并解绑实例", "list_rooms": "列出聊天室", "chat_image": "读取缓存图片",
    "send_message": "发送聊天消息", "members": "查看在线玩家与群成员", "chat_ws": "订阅实时聊天消息",
    "list_presets": "列出预设和可配置字段", "status": "读取预设安装状态", "refresh": "刷新缓存",
    "reload_preset": "重载预设插件", "get_config": "读取预设配置", "update_config": "修改预设配置",
    "install_preset": "安装预设", "copy_config_to": "复制配置到其他实例", "install_preset_to": "批量安装预设",
    "cached": "读取备份缓存", "usage": "查询磁盘占用", "backup_list": "列出备份", "export_backup": "导出备份",
    "import_backup": "导入备份", "restore": "恢复备份到指定实例", "skin": "读取玩家皮肤",
    "litematica.list_files": "列出投影", "upload": "上传投影", "info": "读取投影信息与材料清单",
    "download": "下载投影", "delete": "删除投影", "preview": "预览投影", "list_players": "列出玩家",
    "update_player": "修改 OP、封禁和 MCDR 权限", "create_entry": "创建文件或目录",
    "rename_entry": "重命名文件或目录", "delete_entry": "删除文件或目录", "list_files": "浏览实例目录",
    "get_content": "读取文本和版本号", "put_content": "保存文本内容", "create": "新建分片上传",
    "local_directories": "浏览面板主机目录", "import_source": "从直链或本机目录导入",
    "confirm_import": "确认导入设置", "export_server": "整包导出已停止的实例",
    "download_link": "获取限时下载地址", "download_export": "凭临时票据下载整包",
    "uploads.status": "查询传输进度和识别结果", "discard": "清理传输任务和临时文件",
    "chunk": "写入二进制分片", "complete": "结束分片上传并开始处理",
}

NOTES = {
    "bootstrap": "未初始化时显示创建所有者页面，注册开关由系统设置控制。",
    "setup": "仅当系统尚无用户时可调用，创建第一个账号并返回登录令牌。",
    "verify_request": "生成验证码并暂存玩家名，随后在游戏内输入返回的绑定指令。",
    "login": "返回 token。仅登录会话可管理密钥、注销、改密或修改本人的玩家绑定。",
    "logout": "注销登录会话不影响独立的 API 密钥。",
    "change_password": "修改成功后，原会话和 API 密钥都会失效。",
    "create_server": "server_type 支持 vanilla、fabric、forge 和 velocity。除 velocity 外须传 mc_version，除 vanilla 外须传 loader_version。创建后查询实例列表跟踪安装状态。",
    "check_reinstall": "返回 plan_id 和 rows。先检查候选项，再将选择结果提交到重装接口。",
    "change_installed_mod_version": "先 GET 同一路径，使用返回的 source、sha1、mc_version 和选定的 version_id。",
    "superflat_apply": "layers 至少一层。overwrite=true 会删除原世界，操作前请停服并备份。",
    "create_from_server": "请先停服。force=true 会尝试强制停止运行中的实例。",
    "restore_archive": "恢复会覆盖目标世界。请先停服并备份，force=true 会尝试强制停服。",
    "archive_versions": "存档版本与创建实例使用同一份 Minecraft 版本目录。",
    "create_user": "管理员可创建 user 或 helper。密码长度为 1 至 72 个 UTF-8 字节。",
    "update_user": "只能管理低于自己角色的账号。重置密码或降至管理员以下会撤销该用户的密钥。",
    "get_settings": "响应可能包含 OneBot 凭据和代理信息，请勿写入日志。",
    "update_config": "先从预设列表取得 key 和 fields，再提交 values 对象，键为字段标识。",
    "get_job": "status 为 running、done 或 error。查看 downloaded、total、message 和可选的 result。",
    "create": "kind=file 必须提供 server_id。kind=package 用于上传服务器包。size 单位为字节。",
    "chunk": "按 received 提供 offset，正文直接发送文件字节，每片最多 4 MiB。可附 x-chunk-sha256 小写十六进制摘要。",
    "import_source": "source=url 时传 url，source=local 时传主机目录 path。",
    "download_link": "导出状态为 done 后调用，返回含 ticket 的相对 url，有效期 120 秒。",
    "download_export": "使用 download-link 返回的完整地址。此接口只验证短期票据。",
    "put_content": "revision 取自最近一次读取文件内容的响应。冲突时请重新读取后再保存。",
    "rename_entry": "revision 取自目录列表中的目标条目，name 为新名称。",
    "delete_entry": "JSON 正文中的 revision 取自目标条目。返回 job_id 后查询后台清理进度。",
    "skin": "texture_hash 为 32 至 64 位小写十六进制纹理标识。",
    "list_rooms": "返回聊天室的 id 与名称，不包含互联组配置。",
    "copy_to": "targets 为目标实例 ID 数组。将此分类下的全部已安装文件复制到指定实例。",
    "replace_library": "通过表单字段 file 替换中央库文件，同时更新符合条件的非保护实例中已安装的副本。",
    "console_ws": '连接后回放日志并推送 {"type":"log","line":"…"}。发送 {"command":"list"} 执行命令，失败时收到 error 消息。',
    "chat_ws": "连接后回放并推送消息对象，含 source、sender、text 等字段。发言请调用 POST /api/chat/{group_id}/send。",
}

MEDIA = {
    "download_archive": "application/zip 或 application/octet-stream",
    "chat_image": "图片文件", "skin": "image/png", "download": "application/octet-stream",
    "export_backup": "application/x-tar", "download_export": "application/zip",
    "download_reference": "text/markdown",
}

# 仅补充没有声明具体 response_model 的接口，优先使用实际模型。
RESULTS = {
    "health": '{ status: "ok" }', "logout": "{}", "proxy_secret": "{ secret: string }",
    "suggest_port": "{ port: integer }", "preview_start_command": "{ command: string[] }",
    "get_rcon": "{ enabled: boolean, port: integer, password: string }",
    "test_onebot_private": "{ ok, status, retcode }", "get_catalogue": "{ id, name, version, description, authors }[]",
    "check_reinstall": "{ plan_id, rows[] }", "installed_mod_versions": "{ mc_version, sha1, source, versions[] }",
    "search_mods": "{ project_id, slug, title, description, downloads, icon_url }[]",
    "mod_versions": "{ id, name, version_number, game_versions, loaders, date_published }[]",
    "get_job": "{ status, downloaded, total, message, file_name, result? }",
    "superflat_apply": "{ data_version, format, mc_version }", "members": "{ players[], qq[] }",
    "configs.list_presets": "{ key, name, description, plugin_id, fields[] }[]",
    "modconfigs.list_presets": "{ key, name, description, server_types[], fields[] }[]",
    "configs.get_config": "{ installed, values }", "modconfigs.get_config": "{ installed, applicable, values }",
    "prime-backup.overview": "{ storage_root?, db_version?, backup_amount?, db_path?, db_file_size?, blob_stored_size?, blob_raw_size? }",
    "usage": "{ bytes: integer }", "backup_list": "{ id, date, stored_size, raw_size, creator, comment }[]",
    "restore": "{ ok, world_path }", "litematica.list_files": "{ name, size_bytes, info }[]",
    "upload": "{ name: string }", "info": "{ regions, size, total_blocks, materials[] }",
    "preview": "{ origin, size, regions[], palette[], blocks[], total_blocks, sampled, layer, … }",
    "server-files.list_files": "{ path, entries[] }", "local_directories": "{ path, parent, directories[] }",
    "download_link": "{ url: string }", "reference": "{ guide[], example, operations[] }",
}

for _shape, _names in {
    "{ ok: boolean }": (
        "verify_cancel change_password delete_custom_backend reorder_servers reinstall_server cancel_install "
        "delete_server reload_changed reload_plugin delete_plugin delete_library delete_mod delete_archive "
        "delete_user delete_group send_message reload_preset update_config install_preset import_backup delete discard"
    ),
    "{ job_id: string }": (
        "install_plugin install_mod reinstall_mods change_installed_mod_version create_from_server restore_archive delete_entry"
    ),
    "{ results[] }": "proxy_wiring_status wire_proxy configure_join_motd copy_to copy_config_to install_preset_to",
    "{ status: string }": "start_server stop_server force_stop_server runtime_stop",
    "{ status, processes[], queued[], message? }": "runtime_status runtime_start",
    "{ file_name, enabled }": "switch_mod switch_plugin",
    "{ file_name: string }": "upload_mod upload_plugin upload_library replace_library install_from_library",
    "{ file_name, id, name, version, loader, size, enabled }[]": "mods.list_installed mods.list_library",
    "{ file_name, id, name, version, authors, enabled, is_dir }[]": "plugins.list_installed plugins.list_library",
    "{ installed, scanned_at }": "configs.status configs.refresh",
    "{ status, scanned_at }": "modconfigs.status modconfigs.refresh",
    "{ overview, backups[], usage, scanned_at }": "cached prime-backup.refresh",
    "{ path: string }": "create_entry rename_entry",
    "{ path, text, revision, entry_revision, editable, size_bytes, modified_at, … }": "get_content put_content",
    "{ id, name, size, received, status, stage, processed, total, message, server_id, chunk_bytes }":
        "create import_source confirm_import export_server uploads.status chunk complete",
}.items():
    RESULTS.update(dict.fromkeys(_names.split(), _shape))

RESULTS["update_player"] = "{ name, uuid, op_level, banned, ban_reason, mcdr_perm, online }"
RESULTS["list_players"] = RESULTS["update_player"] + "[]"
