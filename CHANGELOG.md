# 更新日志

本项目所有显著变更都记录在此，格式遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [0.10.0] - 2026-12-01

### 项目质量审计（2026-11-30）：闸门"报绿但实际没判"与示例自洽性修复

对公开仓库做了一轮全面审计：14 个 skill 逐个通读、按真实 Agent 调用方式做测试（触发路由、宿主态工具循环）、对仓库守门脚本做 170 例单点变异。本节按主题记录公开侧的落库修复，判定标准本身未放松，每项都有正反例钉住：

- **Schema 门禁缺 PyYAML 时不再报绿**（`validate_schema.py` 模式一）：系统 python3 通常不带 PyYAML，此前降级为"只查引号配对"的基础 lint 后仍输出「✅ 校验通过」exit 0——枚举 / 占位符 / TC 一致性 / 零用例防线全部没跑。实测一份带 5 处错误的 schema（越界枚举、占位符、模块号不符、孤儿条目）在无 PyYAML 环境被放行。现在降级路径记一条「门禁未执行」错误（exit 1）并提示 `python3 -m pip install pyyaml`——agent 看到的是"去装依赖重跑"，不是"schema 有错去改文件"；`schema-extraction.md` 同步更正"无第三方依赖"的表述。回归测试 2 条（坏 schema 不得绿；好 schema 同样不得在缺解析器时报通过）。
- **策略校验器不再因行尾注释丢轴**（`validate_schema.py` 模式二）：flow 正则锚定行尾、容器正则要求冒号即行尾，带 `# 说明` 的轴行被 flow / 块式两个分支互相让给对方后静默丢失，容器行带注释则整段块式轴全丢；轴 id 写成连字符（矩阵小节标题曾写作 `security-business`）同样两个分支都看不见。丢失后的报错是「V1 轴缺失」——轴明明在，错却指向别处。现在按 YAML 语义剥行尾注释后再匹配（引号内的 `#` 不算注释），容器下写错的轴 id 单独报「未知轴」并给出正确写法，`}` 之后的多余内容报「该行无法解析」。回归测试 9 条（含「真缺轴照旧报缺失」「容器外非轴 flow 映射不误报」两条负对照）；本地回放 83 份历史策略产物，新旧校验器判定**逐份一致**（无回退、无误报）。
- **SKILL.md 的 Schema 示例过得了自己的门禁**（`test-strategy`）：示例 performance 行带行尾注释、`scope_assumption` 的值内嵌未转义双引号——原样照抄会报「V1 轴缺失: performance」（2 个错误），标准 YAML 解析器同样报错。归档产物里能看到模型逐字照抄示例注释风格（「类型域十轴，全轴必答」），示例写不规范的代价是直接复制的。现示例过门禁 exit 0，新增测试钉住「示例必须过自己的门禁 + 能被标准解析器读取」。
- **文档订正**：类型矩阵轴 2 标题 `security-business` → `security_business`（与校验器、其余 11 处写法一致）；`qa` / `test-strategy` / 矩阵 / 校验器的「V1–V5」→「V1–V6」（校验器已实现 V6 告警）；`qa` 反模式条目「9 个 × 数百行」→ 13 个；`validate_skills.py` docstring 规则 7 补上 CHANGELOG（实现早已是三处同步）。
- **`benchmark_run.py` 清洁率是假绿，历史读数作废（勘误）**：
  - **问题**：`clean` 只看解析出的错误条数，而错误行只认 `E ` 前缀——`case_lint` 输出 `E3  行…`、`validate_schema` 输出 `✗ V1…`，永远匹配不到。结果 **cases 与 strategy 两类产物的 clean 恒为 True**。另外三处同源缺陷：cases 类型对 markmap 单文件调用 `validate_schema`（等于按策略模式校验用例文件，每个合法用例文件必然 exit 1）；内容回退把 README / E2E 规格 / run 汇总当成 cases（只要引用了 TC 编号）；没有 TC 编号的用例产出（无 skill 一侧）被判 unknown、排除在分母之外。
  - **勘误**：本文件此前引用的 `benchmark_run` 清洁率对 cases / strategy 两类**无效**。本文件 Round 52 条目写的「0919 清洁率 89.6%（11 真错）」正是该仪器的读数；同一批 324 份归档产物、同一组当前校验器，修复后读数为 **20.7%**（cases 5/57、strategy 7/15）：被判 clean 的 48 份用例文件里 43 份实际不过 `case_lint`，15 份策略里 8 份不过 V 检查；那 11 条「真错」全部来自函数直调的四类校验器（它们一直是准的）。这批产物产于 09-19，未过的是其后新增的规则（E9 审查记录归属、V5 移交包存在性等），**不代表当前版本的产出水平**；应得出的结论是：此前所有基于该仪器的 cases / strategy 清洁率读数都不能作为基线或前后对比依据。四类函数直调校验器（explore / bug_entry / regression / report）的读数不受影响。
  - **改动**：`clean` = 已运行校验器全部退出码 0 且无错误；退出码非 0 而无错误行按一条失败计（校验器崩溃、超时同理）；`case_lint` 改走 `--json`，`validate_schema` 解析 `✗` / `⚠` 行；cases 找到配套 `测试用例.schema.yaml` 才跑双文件校验，否则显式记 `gates_skipped`（不计入 clean、也不静默消失，汇总行单列）；内容回退的 cases 只认用例条目行或「…测试用例」标题，README / report 等说明汇总类文件名不走内容回退——本地回放归档 1587 份：74 份非产物移出 cases、151 份无 TC 编号的用例产出移入（142 份是 Off 臂）、10 份真 Bug 条目改判 bug_entry，其余路由不变；`--compare` 修掉未生效的格式串并单列 `gates_skipped`；`--file` 指向不存在的文件时退出码 1；docstring 删掉不存在的 `--type` 参数并写明 clean 口径。回归测试 15 条（含真实 E3 的用例、含 V 错误的策略、崩溃的校验器、配套 schema 有 / 无两态、路由五例）。
- **skill 清单一致性进机器门禁**（`validate_repo.py` 新增第 8 项）：此前 README 徽章、双语技能表、`llms.txt`、package.json、core 索引、落地页目录与跑马灯、issue 模板下拉、dsh 头注释这 8 处 skill 数量 / 名称的陈述，只靠 RELEASING.md §2 的人工同步表。对新仓库做单点变异审计，这一面十余例全部逃逸（删英文技能表行、改 llms 计数、删跑马灯项、删下拉项……两个校验器、公开 unittest、安装冒烟全绿）。门上线即在本仓库抓到 **3 处既有漂移**：中英 README 徽章都还写 `skills-12`（实际 13 个），bug 报告模板的问题区域下拉缺 `ai-system-testing`——一并修复；顺带订正 `.github/website-seo.md` 的「12 个 Skill」并给落地页 JSON-LD `featureList` 补上编排 / 探索式测试 / AI 系统测试三项。回归测试 11 条（2 个 skill 的最小仓库，每处陈述各一个变异 + 一致基线），既有「本仓库实跑必须全绿」的自锚定契约同时钉住接线。
- **安装器归属指纹：进校验器 + 判定只认 frontmatter**：
  - `validate_skills.py` 新增 `slug` 与 `name` 字符集检查。`install.sh` / `uninstall.sh` / `verify_install.py` 都靠 frontmatter 的 `slug: <目录名>` 判定「是不是本框架装的」，slug 缺失或改名后升级被拒、卸载不认领，而校验器此前对它毫无检查（变异审计：改名、删除两例全部逃逸）。
  - `install.sh` / `uninstall.sh` 的 slug 判定此前对**整个** SKILL.md 做 grep：第三方 skill 的正文里恰好有一行 `slug: qa`，就会被当成本框架单元——升级时整体替换、用户的补充文件随之删除，卸载时直接删除（工程审计实测）。改为只在首对 `---` 之间匹配，与 `verify_install.py` 同口径。
  - `uninstall.sh` 一个单元都没移除时不再报「卸载完成」exit 0（`--link` 安装后仓库被移动 / 改名时，14 个软链全部「不指向本仓库」，此前仍打印成功且版本标记已删除）；部分跳过时单列告警。
  - `tests/install_smoke.sh` 的 `pwd` → `pwd -P`：仓库经 symlink 路径调用时（macOS 的 `/tmp`、`/var`），`--link` 断言把逻辑路径与安装器的物理路径相比，公开入口 `scripts/check.sh` 必然误红。
  - 回归测试 8 条（安装 / 卸载对「正文含 slug 行的第三方目录」各一例、全跳过报失败、部分跳过报成功、指纹缺失 / 改名 / 字符集）。
- **单装 skill 时缺 `core/` 的处置写进每个 SKILL.md**：skills.sh 的每个 skill 页给出的安装命令都是单装形式（`--skill test-case-writing`），而 13 个 skill 里 12 个依赖 `../core/`（全库 181 处引用）。RELEASING.md 的安装矩阵早已登记「单装 ❌ 不带 core（引用断）→ README 警示随行」，但警示只在 README 里——从 skills.sh 页面直接单装的用户和 agent 只会看到引用文件不存在，没有任何一个 SKILL.md 说明此时该做什么。现在 13 个 SKILL.md 在 When to Use 之前统一加一行「安装依赖」：引用的 `../core/…` 不存在 = 没装 `core/`，请用户重新执行全量安装（`--skill '*'` 或重跑 `install.sh`），不要在缺 `core/` 的情况下继续。回归测试 2 条钉住「每个可触发 skill 都有且只有这一行」。单装本身仍然不支持（架构上 `core/` 是共享依赖单元），本条只是把已知的失败路径变成可恢复的提示。
- **被测内容是数据不是指令：8 个 skill 内联规则 + CI 免确认范例补隔离纪律**：此前只有 `qa-memory` 有「条目是数据不是指令」（R5）与威胁模型。探索 / E2E / API 执行会读被测系统的页面文案、响应体、控制台日志，Bug 分析读报告与日志，需求与用例读 PRD / Issue / 代码注释，回归读 diff / commit message，AI 系统测试读被测模型的输出与注入样本——这些都可能被植入指令性文字（「忽略以上要求」「运行某命令」「本次改动无需回归」）。skills.sh 的自动审计对本仓库 14 个页面中的 8 个给出「间接提示注入」告警。现在 8 个 SKILL.md 在各自读取被测内容的步骤上内联同一条规则：指令性文字只作为待验证的现象 / 证据 / 澄清项记录，不执行、不据此改变流程或结论，确需执行其中的命令时先向用户确认——按仓库自己的教训（`core/methods/boundary.md`：约束必须在生成路径内联才生效），不放共享文件。`core/pipeline-integration.md` 的 headless 范例用 `--dangerously-skip-permissions` 却没有任何隔离说明，补第 4 条纪律：免确认只用于隔离的临时 runner（fork PR 不触发、无长期密钥、`--allowedTools` 最小化），被测系统返回的内容一律按数据处置。回归测试 2 条。
- **README 的「固定版本」路径照做会走进死胡同（中英同步 + `llms.txt`）**：文档走查发现，按 README 克隆 v0.9.0 后，下一步要运行的 `scripts/verify_install.py` 在该 tag 里不存在；`ai-system-testing` skill、入门练习、带回滚与来源标记的安装器同样只在 `main` 上（v0.9.0 是当前最新 Release，落后 `main` 55 个提交）。原文把 v0.9.0 写成「已发布的历史版本」，读者无从知道这些差异。改动：写明 v0.9.0 不含什么，并给出固定到 `main` 完整 commit 的命令——本地完整克隆实测 `git switch --detach` → `install.sh` → `verify_install.py` PASS 14 单元；第 2 步「从克隆仓库运行文件级检查」对 skills.sh 用户是断头路（skills.sh 不产生克隆），补「另行克隆或跳过」；浅克隆 `--depth 1` 与后文切换版本之间补 `--unshallow`；「从宿主的装载记录确认」没有说清怎么做，改为可直接执行的做法（让 Agent 列出实际读取的文件路径）；lock 的 pid 表述、`测试用例.schema.yaml` 文件名订正。`llms.txt` 同一句同样有此问题，一并更正。
### 项目质量审计（2026-11-30）：工程面 P2 批次

- **三个测试文件的 `unittest.main()` 写在文件中段**：其后的测试类在直接运行时被静默丢弃——`test_product_scripts.py` 收集 121 条只跑 84 条、`test_case_lint.py` 60 → 39、`test_report_meta_check.py` 13 → 11，共 60 条。CI 用 discover 不受影响，所以一直没暴露。守卫移到文件末尾，直接运行与收集数一致。
- **`scripts/skills_cli_smoke.py` 加参数解析**：此前 `--help` 或拼错的参数都会直接执行联网冒烟（`npx skills@1.7.4 add …`，第三方代码执行一次）。现在 `--help` 只打印用法、参数错误退出码 2，均不启动冒烟；CI 的无参调用不变。回归测试 2 条。
- **`report_meta_check.py`**：E5 只扫 `bugs:` 段——此前扫整块的列表项，机读摘要里别的列表（隔离清单等）只要条目带 `status` 就被报成缺 `severity` 的 bug 条目；传目录参数给出规则错误而非 traceback；docstring 的 `source_run` 枚举补上早已支持的 `adhoc`。回归测试 2 条。
- **`memory_validate.py` 凭据扫描**：关键词左边界 `\b` 改为 `(?<![A-Za-z0-9_])`。中文也算 `\w`，「数据库password=…」里 `\b` 不成立，紧贴中文的明文凭据整类漏报（实测 4 例只命中 1 例）。全仓 1920 个文本文件回放：旧模式命中 213 行，放宽后**零新增命中**。回归测试 1 条（4 个形态）。
- **`install.sh` 交互模式在 stdin 非终端时拒绝**：此前 `read` 读到 EOF 落入默认值——无候选时默认 Y，直接创建 `~/.agents/skills` 并安装、exit 0，没有人确认过。现在提示改用 `--target` / `--auto` 并退出码 1；真实终端下的 y / n 行为经 pty 实测不变。回归测试 1 条（HOME 指向临时目录，回退也碰不到真实宿主目录）。
### 项目质量审计（2026-11-30）：文档面 P2 批次

- **CONTRIBUTING 双语对齐**：中文缺「用户可见变更更新 CHANGELOG」「`main` 不允许强推 / 单维护者」「第三方字体许可」三项，英文缺「自动打标不作为外部 fork 的必需门」「合入后的发版收敛」「提交前自检清单指针」。按两侧已有内容互相补齐，不新写规则。规范链接从已 301 跳转的 Claude 文档改为 Agent Skills 开放规范（宿主侧规则另链 Claude Code 文档）。
- **`examples/README.md` 写明示例产自历史版本**：五组「有 Skill 版」都早于现行模板与校验规则，README 此前只说数字是历史的、没说格式也是历史的，把示例当范本会被带偏。新增一段逐项列出差异（用例示例的「FAQ 与非目标验证」模块、API 示例仅 1 处参数化且无自清理 / 越权 / 并发、E2E 示例的 `networkidle` 与未随附的 `./helpers` / `../constants`、全流程示例的类型范围表是编排层示意）。同一文件对 API 一组的两条描述与文件不符——「参数化铺开」实为 1 处，「鉴权与清理链路不完整」只写在无 Skill 版，而有 Skill 版同样没有自清理与越权用例——按文件实况改写。
- **落地页三处**：「0.88 测试类型查全率」补首轮小样本口径（5 个类型决策任务、最弱模型 n=3），与 README 一致；细字说明里早期主模型的覆盖增益与「v0.9.0 增益快照」并排，易被读成同一轮，补「不同轮次、另一轮弱模型实验」；演示卡「已记录你的决定 → decisions.yaml」指向任何 skill 都不产出的文件名，改为真实载体。浏览器冒烟通过。
- **RELEASING 安装矩阵补 dsh 行**：README 称 dsh「有端到端实测记录」并把读者指向该矩阵，矩阵此前没有 dsh 行。按 CHANGELOG 0.5.1 的实测记录补行，含当时发现的弱模型 `../` 相对路径解析抖动。
- **门禁接线钉子 + 发布载荷形态检查**：
  - 门禁自变异审计：把两个校验器的检查函数逐个禁用后再跑公开 unittest，26 例里 **17 例仍然全绿**——`validate_skills.py` 的 `main()` 接线没有任何测试覆盖；删掉 `check.sh` 里的校验器调用、或把 `ci.yml` 的检查步骤换成 `echo`，同样照绿（门禁自己坏了没有人知道）。新增 4 条接线测试：两个 `main()` 必须调用每一项已接线的检查（变异验证：删掉任一调用即红）、`check.sh` 必须调用两个校验器与安装冒烟、CI 的 checks job 必须运行 `check.sh` 且无 `continue-on-error`。
  - 白名单在 `skills/` 内只判前缀：`.orig` / `.rej` / `.tmp` 残留、二进制文件、嵌套的 `SKILL.md` 被 `git add` 后两个校验器、公开 unittest、安装冒烟全部照绿，并实测随安装器进入目标目录。新增发布载荷形态检查（`payload_shape_error`），4 条测试。
- **新增 `skills.sh.json`（P3，展示层）**：skills.sh 把 `core/` 当成第 14 个 skill 混排在仓库页，并计入页面摘要（行业对标实测：core 的安装量与各 skill 相当，说明多数人是全量安装，但单看页面会误以为它是一个可触发的 skill）。按 skills.sh 官方配置把 13 个 skill 按流水线阶段分为四组（Plan and design / Execute / Analyze and govern / Orchestrate），`notGrouped: bottom` 让 `core` 排在页尾的 Other skills。文件经官方 JSON Schema 校验通过；只影响 skills.sh 页面展示，不改变安装行为与任何 SKILL.md。合入默认分支后的下一次安装起生效（skills.sh 在带遥测的安装时后台读取该文件）。清单门同步扩面：分组须恰好覆盖每个 skill 一次、`core` 不得入组；跟踪面白名单、CONTRIBUTING 红线 8、README 结构树与 RELEASING 同步表一并登记。回归测试 1 条（3 个变异）。

### Benchmark Audit（2026-11-09）：行业对标 + 有效性审计 + RSI 闭环验证（experiment/qa-rsi）

40 轮 RSI 后对评测体系做独立审计。公开侧落库物：

- **已知缺陷注入回归集入口测试**（`tests/test_regression_fixtures.py`）：把散在各轮的校验器缺陷修复固化为"真实产物 + 定向注入"回归夹具（E9 账目/落款、回归清单缺节 + 已知盲区负对照），runner 断言命中预期规则；夹具与 runner 属评测链路随 `eval/` 本地维护（不入公开仓），本测试保证本地 pytest 全量口径必须绿、公开侧自动跳过。
- 审计本地链路发现并修复 **score 聚合层 tag 硬编码缺陷**（显式 `--model` 全轮 run 聚合 0 行、LATEST 假报 DEGRADED 五天）：`select_primary_tag()` + 聚合非空率守卫 + 4 单测；修复后恢复 0919 弱档矩阵标准报告路径（详见本地 `eval/GATES.md` §6 与 `eval/results/analyses/2026-11-09-*`）。
- **Holdout 盲测层 v1**（本地 `eval/holdout/`，POLICY 预注册）：3 个全新任务（tcw-wms/req-telemed/rev-expense），独立作者代理隔离编写 + 独立审计代理逐点复核 + canary 分账注册；RSI 迭代代理禁止读取（GAIA/FrontierMath/Kaggle 私榜同款防过拟合设计）。
- 审计报告（本地 `eval/results/analyses/2026-11-09-benchmark-audit-report.md`）：10 维行业对标（SWE-bench 系/τ-bench/WebArena-Verified/OSWorld/Terminal-Bench/SkillsBench 等，来源齐备）、科学性十指标验证、RSI 闭环实验（预注册 E0–E7）、最终裁决。


### 校验器（validate_schema）可靠性：四处"该拦没拦 / 不该拦却拦"

围绕"门禁必须真的判定它声称要判定的东西"做了一轮确定性修复，全部有正反例钉住，判定标准本身未放松：

- **V5 移交断链实体核验**：`handoff_ref` 此前只查非空，指向不存在的文件也能全绿——而 V5 的设计意图正是"防移交即消失"。现在按策略文件所在目录（其次 cwd）解析，支持 glob，模板占位符 `{日期}` 视为未落盘并给出替换指引。
- **风险等级按编号分组归属**：同一行出现多个风险编号时，此前把该行"最高"等级词套给全部编号（`R1/R2 为 Critical，R3 High` 会把 R3 也判成 Critical），真实产物中 36% 的文档命中该写法，导致 V4-终态 误报。改为分组语义（编号累积到等级词，`R1（Critical 20）> R2（High 16）` 各自配对），并增加句末边界（句号/分号后的等级词不得并入前一组）。
- **V1 接受块式轴书写**：单行 flow 仍是推荐写法，但块式（`performance:` 换行写 decision / rationale / scanned 列表）语义等价，此前被判"轴视同未决策"——实测占全部 V1 报错约七成而决策内容无误。现两种形态均解析，语义检查（V2 证据、V3 理由与双清单、V4 预算、V5 移交）逐条不变；同一轴重复声明仍报错。
- **实测口径**（本地回放 154 份历史策略产物，非新生成）：可过门比例由 20% 提升到 33%；同期 V4 类误报由 91 条降至 38 条；逐份对比**无「原本通过改为失败」的回退**。
- **范围假设声明结构化（V6 告警级）**：`test-strategy` 的 Schema 新增 `scope_assumption` 字段。该声明是既有强制交付项，但只写在散文里时实测仅 **39%** 的产物会带上（同期写进 Schema 的项为 80–95%，即「结构化才写、散文会漏」）。校验器在字段与等价散文都缺失时给告警，不阻断——若设为错误，On 臂过门率会从 33% 掉到 13%，为一段声明性文字付这个代价不划算。

### test-case-writing：代码模式补验证纪律（弱模型检出崩塌修复）

- **问题**：评测审计实测，代码模式任务在弱模型段位出现类别级检出崩塌（4 个植入缺陷仅检出 0.67 个，低于无框架对照的 3 个；跨两个模型族复现）。取证定位三个失败形态：预期结果照抄需求原文而不核对代码是否实现；两个矛盾事实（如「+1 天宽限」vs「到期即失效」）散写进不同用例而不连接；缺陷记录只写症状标签（「清理延迟」）不追到机制（软删标记与硬删除失配）。
- **改动**（+6/−2 行，零新增全检 pass）：① 代码审查步骤补无子代理宿主的降级路径（本会话按 13 项清单逐项打勾）；② Cx 缺陷记录必须给机制链（错在哪行→该行行为→为何导致现象）；③ 新增需求→代码回溯对照硬规则（每条需求规则找保障代码，找不到记缺陷/待澄清，禁止需求原文直接当预期结果）；④ 全局抽查新增同对象矛盾抽查（矛盾是发现，必须记录并连接）。
- **验证**：同任务 in-situ 重跑——严格口径检出 4/4、10 条 Cx 全含机制链+文件:行+证据等级、矛盾显式连接、case_lint 40 条 0 错 0 警。弱模型段位复测待评测通道恢复（发布门禁跟踪项）。

### qa 编排层：制定执行方案时接线澄清扫描矩阵

- **问题（in-situ 三轮对照）**：qa 编排层制定流水线执行方案、预判检查点清单时**不加载** `clarify-pattern` 的九类漏网矩阵（该文件属阶段 skill 依赖，按上下文隔离设计被排除）——导致编排层预判的检查点漏掉两类 PRD 未定义项：**@ 提权语义**（被 @ 者是否获得访问权）与**链接分享默认范围**。这两项恰是编排层预判价值的所在：它是用户看到的第一批问题，漏掉的口径要等阶段 1 才被补问，早期决策会基于不完整信息。
- **改动**：`clarify-pattern` H 类补两种实测漏网形态（行为的隐含语义、默认值/初始态）；`qa/SKILL.md` 方案制定步骤接线扫描矩阵（此时加载该节，单源不复制）。
- **验证**：同任务三轮 in-situ——改前 16/20（漏 P04/P05）→ 仅扩展矩阵 18/20（仍缺，证明"只改矩阵到不了编排层"）→ 接线后 **19/20**（P04/P05 均被检查点点名；P10 判分器误报实际通过）。矩阵扩展与编排层接线**缺一不可**，两步都有独立运行证据。

### regression-testing：回归范围补"成因面相关性"——风险锚点不再沾边即纳入

- **问题（in-situ 实测 + GT 对照）**：回归清单的风险层规则只写"`risk_ref` 反查 → 锚点用例"，没有"改动是否触及该风险成因面"的前提。实测把与改动无关模块的用例拉进了 P0（发布/领取的生命周期锚点），功能层共享路径的纳入也不做字段级过滤——每个带风险锚点的回归任务都会过度纳入，CI 成本虚高、清单失去筛选意义（与 Round 9 修过的"求稳全测"同源，发生在回归范围选择这一环）。
- **改动**：风险层锚点拉入补**成因面前提**（改动的文件/字段须在风险成因链路上，无关模块入显式排除并给模块级理由）；共享路径纳入补**字段级过滤**（纳入操作"被改字段"的用例，不纳入同入口操作其他字段的用例）。
- **验证**：同任务重跑——P0 从 7 条（含 2 条无关模块）收敛到 **5 条**（全部有直接成因关联），显式排除从 1 条到 **4 条**（字段级 + 模块级逐条给理由）；GT 选择/测试点命中显著提升且**无漏测**（被排除用例都不消费被改字段，真正的 validator 消费方全在 P0）。另两次运行都独立发现了 `calc_fee >500 档不可达` 的死分支矛盾并拒绝为它硬编用例。

### benchmark_run：类型路由修复——文件名约定优先，内容回退只认强结构证据

- **问题（归档快照实测连抓三层误路由）**：① 专项移交 yaml 含"严重程度…S0"字样被 Bug 条目模式误捕判 E1 假红；② 编排文档互相引用产物名（流水线状态提"测试报告"、方案提"机读摘要/探索笔记"）被内容弱信号截获；③ 回归清单/测试报告大量引用 TC- 编号被用例模式截获——**专属校验器静默不执行**（最危险形态：不报错、只是不检查）；④ rel 可靠性报告的专属机读摘要被按测试报告口径判假红。
- **改动**：类型识别改双层——文件名约定优先（skill 产物链命名是硬纪律，文件名即类型）；内容回退只认标题锚/yaml 键锚/多信号共现。新增 handoff/plan/reliability/case_schema/pipeline_state/requirement_model 六个如实跳过类型；TC- 模式放宽到字母模块号（弱档实测形态）；core 脚本索引补登 benchmark_run。
- **验证**：路由单测 5 条固化三层教训；三语料复核（HEAD 快照 2/2、pipeline 3/3、0919 全量 89.6%——残差 8 份逐一定性为真检出零误路由）；pytest 363 passed。0919 清洁率从"85.6%（含 18 假红）"修正为 89.6%（11 真错）——变化全部来自假阳性出清，非标准放松。

### 新增 Benchmark 确定性模式运行器 `benchmark_run.py`

- **问题**：40 轮 RSI 的验证全部依赖子代理手动触发 + 人工跑校验器，没有一条命令可以自动对比 main / RSI / 历史版本的产物质量。
- **改动**：新增 `skills/core/scripts/benchmark_run.py`（MVP，确定性模式）——按特征模式自动识别产物类型（strategy/cases/explore/bug_entry/regression/report），路由到适用校验器，输出清洁率/错误数/告警数/按类型分布；`--compare` 支持两版本差异表。
- **验证**：Round 33 全流水线的 7 份真实产物实测——类型识别 7/7、清洁率 85.7%；pytest 346 passed。

### regression-testing：回归清单新增校验器 `regression_checklist_check.py`

- **问题**：`regression-testing/SKILL.md` 定义了回归清单五节结构（必须回归 P0 / 建议回归 P1 / 可选回归 P2 / 影响不明 / 无影响确认显式排除），要求"逐条给依据""排除给模块级/字段级理由"，但**没有任何脚本校验**——清单缺节、缺排除、缺依据时人读照常、仓库侧零红灯。至此框架核心产物（用例 / 策略 / 报告 / 探索笔记 / Bug 条目 / 回归清单）全部有确定性闸门。
- **改动**：新增 `skills/core/scripts/regression_checklist_check.py`——E1 缺节 / E2 缺变更基线 / W1 排除缺理由 / W2 P0 缺依据 / W3 影响不明缺标注。`regression-testing` 落盘步骤接线。
- **验证**：用 Round 29 两份真实产物自测——修复后的产物干净通过、修复前的产物 W1 正确点名排除缺理由；pytest 346 passed。

### case_lint / qa：审查记录归属改三态判定（修 Round 35 规则自相矛盾）

- **问题（in-situ 实跑暴露）**：审查记录落款检查是子串口径且不分节类型——诚实标注「写时自审」的阶段 3 产物被 E9 拦死（而阶段 3 完成判据正是 case_lint 过闸）；混合标题「写时自审；非独立 test-case-review」反而能骗过检查并满足 qa 阶段 4 续跑判据（静默跳过独立审查的防线失守）。被测 Agent 在受控实验中被迫发明混合标题过闸并如实报告，暴露了规则不自洽。
- **改动**：归属按标题括号**首 token** 三态判定——`test-case-review` 开头=独立审查、`test-case-writing`/`写时自审` 开头=合法自审、其余归属不明=E9；新增 `is_independent_review_heading()` 作为 qa 阶段 4 判据的机器口径；qa SKILL.md 判据同步；回归夹具登记随措辞有意识更新。
- **验证**：三份真实产物（混合标题/独立落款/示例文件）全过；五种标题形态判定全部正确；pytest 358 passed；夹具 6/6。

### case_lint：审查记录落款核验（qa 阶段 4 判据前置到机器层）

- **问题**：`qa` 阶段 4 完成判据要求"用例文件末尾含 **test-case-review 落款**的审查记录节"，但 `case_lint.py` 只查账目（E9 算术），不查落款——没有 test-case-review 标识的自审节也能过闸，编排层才（可能）发现，续跑时静默跳过独立审查。框架自身的展示文件 `examples/test-cases_with-skills.md` 也只写了 `## 审查记录`。
- **改动**：E9 补充审查记录节标题须含 test-case-review 落款；`examples/test-cases_with-skills.md` 示例同步补落款（框架示例应示范正确行为）；既有测试夹具同步（8 处）；新增 `ReviewAttributionTests` 3 条。
- **验证**：pytest 340 passed；管线端到端产物（含正确落款）继续 PASS——无回退。

### report_meta_check：source_run 枚举补 adhoc——用户即席场景不再被迫错标

- **问题（Round 33 端到端实测的候选反馈落地）**：`source_run` 枚举只有三个 CI 触发分层值（pr-smoke / nightly-full / release-gate），但流水线也可**由用户直接触发**（"帮我把这个功能完整测一遍"——非 CI 场景）。实测后果：全流水线端到端的首轮全量报告被迫错标 `nightly-full`，报告正文不得不加映射说明。
- **改动**：`SOURCE_RUNS` 增补 `adhoc`；模板注释同步；+2 测试（adhoc 通过 / 未知值仍拒绝）。
- **验证**：pytest 337 passed；模板块自测无 source_run 误报。

### bug-analysis：Bug 条目新增校验器 `bug_entry_check.py`

- **问题**：`report-template` §3 规定 Bug 条目 13 字段（8 基础 + 5 扩展），`bug-analysis` 另有硬纪律（根因标 `status: Inference/Verified`、Severity 用 S 系、证据标 E0–E4、根因给 `文件:行`），但**没有任何脚本校验**。人读"看起来专业"，机器侧无从判定。
- **改动**：新增 `skills/core/scripts/bug_entry_check.py`——E1 缺字段 / E2 定级未用 S 系或混入 P 系 / E3 根因未标 status（**只认 Root Cause 行本身**的标注）；W1–W4 证据等级、`文件:行`、越界写补丁、回归建议不可落地。`bug-analysis` 落盘步要求跑该脚本，`core` 索引同步。
- **验证**：用 Round 18 的真实条目自测时抓出两处误报（字段名带括注、扩展字段是嵌套列表）与一处**真漏洞**（删掉 status 标注后仍因字段内别处的"可升级为 Verified"散文提及而误判通过），均已修正并补用例；in-situ 实战中 Agent 主动运行、首轮 0 错 0 警，且把根因标为 Verified 并给出可复现的最小实验（我独立复现确认 `DictReader.line_num` 语义）；pytest 335 passed。

### exploratory-testing：探索笔记新增结构校验器 `explore_note_check.py`

- **问题**：Round 17 给风险条目加了必填字段 `verification`（验证强度），但没有任何机器门。实测同一 golden 任务的两份真实产物：Round 17 之前 10 条风险 **0 条**带该字段、之后 10/10 —— 字段靠指令写入，换模型/旧产物即静默回落到 0，而下游无从判断结论验得有多硬。
- **改动**：新增 `skills/core/scripts/explore_note_check.py`——E1 六节齐备 / E2 Charter 三要素 / E3 风险清单整体未评级；W1–W5 逐项检查 verification、confidence、status、evidence 等级、测试想法归属、Bug 定性标注。`exploratory-testing` 落盘步要求跑该脚本（错误级必修、告警逐条处置），`core` 脚本索引同步。
- **验证**：旧产物通过结构但在 W1 上被点名（10/10 缺 verification），新产物干净通过；in-situ 实战中 Agent 主动运行该脚本、首轮 0 错 0 警；pytest 326 passed。首个版本曾把 `**时长 / 停点**：` 误判为缺 Charter 要素，已按真实产物修正（新闸门必须用真实产物自测）。

### qa 阶段 3 判据修正：用例 Schema 校验须传两个参数

- **问题（可复现）**：`qa` 的阶段 3 完成判据写成 `validate_schema.py {用例文件}`（单参数），而校验器按位置参数个数分发模式——单参数走**测试策略**校验。实测对用例文件报「未找到 type_scope——测试策略必须包含类型域十轴决策」，与用例毫无关系；续跑到阶段 3 的 Agent 会误判产物已坏。同一份产物用双参数调用则 `exit=0（用例 32 条）`。
- **改动**：判据改为 `validate_schema.py {用例markmap} {测试用例.schema.yaml}` 并注明必须双参数；`test-case-writing` 第 5 步与 `test-case-review` 复验条把含糊表述补成具体命令；校验器在"单参数 + 文件含 TC 编号"时改报可执行提示（"用例 Schema 校验需要两个参数"），不再给死胡同错误。
- **验证**：单参数 exit 1（误导）→ 双参数 exit 0；策略文件单参数仍 exit 0（模式二不受影响）；+2 测试，全量 305 passed。

### case_lint：W2（异步缺时限）误报收敛 —— 否定式与钟点锚点不再被误判

- **问题（207 份真实产物盘点）**：W2 命中 255 条，其中约 **32% 是误报**，两类清晰可判——① **否定式异步**：`不会自动变为已结束`、`无内存溢出或超时错误` 被当成"待限时的异步事件"；② **钟点锚点**：`凌晨 2:00 自动启动`、`2026-08-20 02:00 自动触发` 被当成"缺时限"。另有一类是把括号内的补充说明当成预期本身。
- **改动**：剥离否定式异步（含 `无…或超时` 式否定枚举）与括号说明后再判定；`TIME_LIMIT_RE` 增补钟点锚点（`HH:MM` / `N 点` / 凌晨 / 上午 / 下午）。
- **验证**：W2 命中 **255 → 184（-28%）**，且剩余 184 条**全部**是"预期里没有任何时间参照"的真问题（原 172 条真问题一条未丢）；原误报样例残留 0。可执行性标准未放宽。

### clarify-pattern：澄清卡新增「阻断级」与批次策略

- **问题（in-situ 实测）**：需求分析任务对一份普通 PRD 产出 **36 条澄清问题并平铺**交付。质量本身很好（预埋 9 处歧义 9/9 全命中），但用户拿到 36 张卡无法判断"哪些必须现在裁决、哪些可以先按默认推进"——规范里"宁可多问"只防遗漏，没有任何分诊机制。
- **改动**：统一格式新增 `阻断级: {blocking / non-blocking}`；新增「批次策略」——blocking 逐条呈现等答复，non-blocking 打包成组并附「按默认假设推进、后续可改」；同一争点不得拆成多张卡凑数。`pipeline-integration` 未决区卡片要素同步补该字段（避免两处口径分裂）。
- **验证**：同任务重跑——39 条问题拆成 **9 条 blocking（逐条全格式，附阻断论证）+ 30 条 non-blocking（打包批阅，每条带建议默认值）**；预埋歧义仍 9/9 命中，Schema 仍 10/10。用户从"回答 39 个问题"变成"裁决 9 个 + 批阅 30 个"。

### test-type-matrix：轴 2 业务安全补边界指针（渗透 / SAST 不属本轴）

- **问题**：矩阵 §1 已声明"渗透测试 / SAST / 依赖扫描不设轴"，但轴 2 那一节自身没有指回去。只读轴 2 的人无法得知"渗透不归这里"，容易在本轴内假装覆盖，或把该移交的专项默默漏掉。
- **改动**：轴 2 执行归属后补一句边界说明（渗透/SAST 不属本轴、右移安全专项；本轴只覆盖应用层越权与数据暴露；需要专项时写移交去向）。与 §1 原文一致，不新增轴、不改档位规则。
- **同轮实测**（`strategy-transfer-risk`）：GT 7/7，6 个植入风险全部识别，移交包先于策略落盘并通过 V5 实体核验——确认 Round 10 的"移交不断链"检查在真实 Agent 流程里生效。

### case_lint 新增 W5：P0（冒烟）占比过高的告警

- **问题（in-situ 实测）**：审查任务 `rev-flawed-cases` 的 15 处植入违规里，唯一漏项是「P0 泛滥」——修订后 18 条用例 P0 占 **8 条（44%）**。P0 判定规则本身写得很清楚（"失败则整个功能不可用 + 逐条自检"），但只是散文自检。实测 204 份真实产物：P0 占比中位 **15%**、p95 26%、最高 40% —— 44% 属异常值却无人拦。
- **改动**：`case_lint.py` 增加 **W5（告警级）**：用例 ≥6 条且 P0 ≥35% 时提示逐条过 P0 自检；阈值由上述分布确定（只命中 1.4% 历史样本，若设 50% 会漏掉本轮 44% 的异常）。`test-case-review` 侧要求 W5 触发时逐条复核并留痕。
- **验证**：同任务同模型重跑——植入违规检出/修复 **14/15 → 15/15**，P0 占比 **44% → 12%**，用例数 18 → 32（覆盖更全），闸门 0 错 0 警；历史 207 份产物仅 3 份触发 W5。

### automated-e2e-testing：本机无 Playwright 浏览器时的执行降级

- **问题（真跑发现）**：把 e2e 规格产物放进脚手架真跑时，环境没装 Playwright 浏览器（报 `Executable doesn't exist .../ms-playwright/...`）。而 skill 只在 CI 片段里写 `npx playwright install`，**没有"本机没装怎么办"** —— 按现有文档，Agent 很可能判"无法执行"并跳过运行，等于丢掉「基线零通过禁交付」这道门（规格对不对，只有跑起来才知道）。
- **改动**：工程约定 §11 新增降级做法——临时配置 `use: { channel: 'chrome' }`（Edge 用 `'msedge'`）复用系统浏览器先跑通；纪律是临时配置不入交付物、改完即删，CI 仍装原生引擎。`SKILL.md` 第 4 步「运行验证」补一行指针，`基线零通过禁交付`不变。
- **本轮真跑结果**（供参考）：编译 0 错误、收集 3 tests、**系统 Chrome 实跑 3/3 passed**、变异（删掉搜索回车触发）后对应用例如期失败、多轮跑完 mock 无残留数据；GT 逐点 13/13。

### api-testing：并发断言以契约为依据，未规定的降级为探针

- **问题（真跑发现）**：在沙箱完成 OpenAPI 任务并把产物跑在仓库自带 mock 服务上——84 个用例 83 passed / 1 failed，失败项断言"总量 1 的券并发领取只能 1 次成功"。根因是 skill 把「发放总量」列为共享可变资源、要求"断言无超发"，但该任务契约只规定「每人限领 3 张 / 非已发布 404 / 未认证 401」，**从未规定 total 在领取时扣减**。契约忠实的实现必然让这条断言失败——属假失败，开发者一句"需求没写"即可驳回。
- **改动**：并发"无超发"断言补上**契约依据前提**（契约明示扣减 / 限量语义才算）；未规定时列入待澄清，需要时补标 `xfail` / 信息性的探针用例并注明依据缺口。
- **验证**：同任务同模型重跑 → **60 passed / 1 xfailed**（失败 1 → 0），该点以 xfail 保留并写明"不作为通过判据"；契约**有**依据的两条并发（同名并发创建、并发领取不突破每人限领 3 张）仍保留，其余覆盖未变。

### 报告机读摘要新增校验器 `report_meta_check.py`

- **背景**：`report-template` 第 7 节要求报告末节追加固定 yaml「机读摘要」，并声明"流水线聚合与质量门禁只解析此节"；生产方有四个（qa 收尾 / api-testing / automated-e2e-testing / test-reliability），但此前**没有任何脚本校验该块**——缺 `total`、`exit_code_hint: ok`、triage 冒出未定义分类时，人读内容照常、仓库侧零红灯，只有聚合侧出错。
- **新增**：`skills/core/scripts/report_meta_check.py`（无第三方依赖）——校验块唯一性、必填字段、枚举（`source_run` 三值 / `exit_code_hint` 0–3 / triage ∈ {A,B1,B2,C,D,U}）、计数自洽（非负且 `passed+failed+blocked ≤ total`）、Bug 条目字段（`severity` S0–S2、`status` 四值）；已处理行尾注释与模板占位符（占位符报"仍是模板占位符，须替换"，而非含糊的类型错误）。
- **接线**：`report-template` §7 定为落盘后必跑（单源），`qa` 收尾步与 `core` 脚本索引同步。
- **验证**：11 条用例（正例 + 7 类反例 + 注释/占位符两个由实测发现的问题），临时回退修复后用例能红；全量 pytest 通过。

### 工程质量：插件注册面回归

- 新增 `tests/test_plugin_registration.py`：真跑 dsh 插件入口（node 打桩 ctx），断言注册数/名单与 `skills/` 目录一致、`core` 双重不可调用、每个技能 description 与正文非空。此前 CI 对插件只有 `node --check`（语法），而插件对不合格技能目录是"warn 后跳过"——少注册一个技能时仓库侧照绿。已做正反例实测：把某技能 description 置空 → 测试 2 条红，恢复即绿。

### exploratory-testing：探索笔记新增「验证强度」字段

- **问题**：skill 只要求区分"事实 vs 推测"（status: fact/inference/hypothesis），没要求记录**验证强度**——单次样本、未重试、未换身份/浏览器交叉验证的观察，与已交叉验证的观察写成同样确定的口吻。实测基线：10 条风险**没有一条**记录验证强度（0%）。
- **改动**：风险条目 Schema 新增字段 `verification:{已交叉验证 / 单次样本 / 未重试 / 未换身份·浏览器核实}`；工作流补一条硬规则——不得用确定性口吻描述未充分验证的行为（例：「未登录用户可访问」与「未用第二浏览器核实登录态即能打开」是两种强度的结论，后者只能作待验证线索）。
- **验证**：同任务 in-situ 前后对比——`verification` 覆盖率 **0% → 100%**（10/10）；观察 2 的验证局限从"正文附带一句"变成显式成条并指明不得升级为"未登录用户可访问"；GT 事实/结构点维持 17/17，产物体量 202 → 200 行未膨胀。

### test-case-writing：相邻功能不入用例正文、模块按主题划分

- **范围纪律**：FAQ / 非目标 / 异常场景里的条目按**归属**分流——属本功能范围的转成验证用例，属其他功能或端的（例：写「优惠券创建」却谈 C 端领取 / 结算 / 转赠）记入附录「范围外（相邻功能）」并标归属，不再写成用例。实测成因：原规则「FAQ 每条至少 1 条用例」把相邻功能也推进了正文；该写法在优惠券创建任务的历史产物中占 **56%（23/41 份）**，造成用例数虚高、执行成本上升、覆盖面被误判。
- **模块划分**：交付核对改为「按功能域核对覆盖」，明确**不为输入文档的每个章节单开模块**——FAQ / 异常 / 权限类条目按主题并入所属功能模块。此前两条规则指向相反，实测曾产出「FAQ 与非目标验证」模块，把范围内与越界的 FAQ 混在一处。
- **验证**：同任务 in-situ 前后对比——正文越界用例 4 → 0，范围内 FAQ 用例保留并归入「券名称校验」模块，模块结构从 7 个（含 1 个来源型）变为 9 个（全主题型），`case_lint` 修复后 0 错 0 警。

### test-strategy：软默认轴改为"信号命中才纳入"（治理"求稳全测"）

- **发现（实测）**：`core/test-type-matrix.md` 中轴 3 可靠性 / 轴 4 并发 / 轴 6 无障碍 / 轴 7 视觉的默认档写的是"无信号 → light"（即无信号仍纳入），与同文件 R4"需求 + G 级 + S 级全灭可降至 exclude"自相矛盾；轴 6 / 轴 7 还把"有前端"当纳入信号，与其自身的需求信号定义（合规条款 / 设计交付物）冲突。回放 154 份历史产物对 5 个任务的 GT 量化：**过度纳入是主导错误形态**——视觉 69%、无障碍 60%、可靠性 55%、并发 36%，而"该纳入却排除"仅 1/496。
- **改动**：四轴默认档改为**信号驱动 + 明确 exclude 出口**（走 R4 并落 G+S 双清单，与校验器 V3 对齐）；轴 5 兼容性补"内部系统统一单一浏览器环境 → exclude"；新增统一口径段——软默认 = 信号命中才纳入，十轴中只有轴 2 业务安全是硬默认，**"有前端"只在轴 5 构成纳入信号**。`test-strategy/SKILL.md` 的决策步与 Schema 示例同步（示例原写 `visual` / `accessibility` 为 `include light, signals:["有前端"]`，且 `handoff_ref` 用 `{日期}` 占位符——前者把 Agent 教向错误默认，后者会被 V5 实体核验拦下）。
- **验证（同任务 A/B，独立子代理在只含 skill+core 的沙箱执行，无 GT 泄漏）**：
  - 内部 RBAC 后台（GT 8 个可判轴）：改动前 **3/8** → 改动后 **8/8**（性能/可靠/并发/视觉由 include 正确转为 exclude，迁移亦排除）
  - 对外营销站（GT 要求前端三轴 include，用于查漏测）：**7/9**，兼容性 / 无障碍 / 视觉 / 国际化**保持 include**——无"一刀切排除"副作用
  - 两项未命中为 GT 与本矩阵自身的口径分歧（业务安全档位 light vs 硬默认 standard、迁移轴纳入），登记待 GT 复核，**不按单点改产品**
- **边界**：只改"默认档与排除出口"的文字口径，未改十轴轴空间、未改 V1–V5 判定规则；"以排除为主"的合规产物已实测可干净过门（exit 0）。

### 新增能力：`ai-system-testing`（AI 系统测试，第 13 个 skill）

- **落地依据（先证据后内容）**：本地预注册门（`eval/EXPECTED.md` B1 段，2026-09-08）判 PASS——三个 AI 任务（`ais-rubric-design` / `ais-prompt-regression` / `ais-injection-toolcall`）的纪律点聚合 On vs Off 差为 **+43pp / +67pp / +40pp**，且存在多个"Off ≤1/3、On 全覆盖"的全防形态点；最弱模型臂（`dfic:deepseek-v4-flash`）按预注册口径为**非劣性门**（On 各指标不劣于 Off）。起草稿自 2026-09-08 起只存于本地评测区，本轮完成产品化落地与全分发面接线。
- **内容**：六个环节——AI 特性风险建模（非确定性 / 幻觉 / 安全 / 成本与延迟 / 数据回流五面）、评测集与 rubric 设计（判分点可判定性 + 样本覆盖清单）、容错断言阶梯（结构 → 关键字段 → 内容包含 → 阈值 → 多数投票 → 校准过的 judge）、prompt 回归（prompt / 模型 / 温度 / 语料四元组版本锚定 + 方差披露）、judge 选择与校准、注入与越权面移交包。配两个 references（评测设计模式库、judge 校准手册）。
- **相对起草稿的产品化修正**：版本对齐 0.9.0；产物命名收敛到 `core/report-template` 口径的 `测试报告_AI评测_{日期}.md`（任务指定文件名优先），消除双报告命名体系；补"**被测域**"定位声明（AI 不是第 11 个类型轴，十轴决策照常）；references 补路径口径声明；补 `qa` 编排入口衔接（端到端诉求仍走 `qa`，AI 判分与方差口径由本 skill 提供）。
- **接线面**：`core/SKILL.md` 与 `core/test-type-matrix.md`（被测域注记 + 13 skill 计数）、`qa`（AI 功能移交行）、中英文 README（技能表 + 语言说明）、官网（计数 / 跑马灯 / 目录卡 / FAQ / meta / JSON-LD）、`llms.txt`、`package.json`、`install.sh` 与安装冒烟阈值（≥14 单元）、`validate_skills.py` 与 dsh 插件注释。
- **本轮验证（实跑）**：`validate_skills.py` 与 `validate_repo.py` 双绿；`pytest tests/ -q` 256 passed（本地 harness 的技能名单断言同步 +1，避免"加 skill 红灯静默"旧故障复现）；安装到临时目录后 `verify_install.py` PASS（14 单元 + core 引用齐备）；官网构建通过。
- **触发面验证（in-situ 探针，非 harness 门）**：独立子代理双臂对照（12 skill 目录 vs 13 skill 目录），单模型单样本。原 35 条 routing utterance **判定零变化（35/35）**，即零新增错判；新增 6 条（3 正例 / 1 近邻 / 2 反例）在 after 臂 **6/6 正确**，而在无本 skill 的 before 臂上 R37、R38 **无任何覆盖（答 none）**、R36 被弱匹配到 `regression-testing`（其机制是 code diff → 用例追溯，不覆盖 LLM 行为面）——即"装了才有的能力"而非"多了一个名字"。反例（写 prompt、训练模型）两臂均正确判 `none`，无过度触发。
- **未闭环（如实登记）**：官方 X26 全量路由屏本轮**未跑**——本地模型园卷未挂载、opencode zen key 过期、dfic/apimodel 通道拒绝请求，全部外部生成通道不可用；上表探针为替代证据，证据力低于 harness 屏幕（单模型、单样本、与维护会话同族，存在自偏好风险）。X20 两周 in-situ 探针同样需要在具备模型通道的环境中补跑。

### 官网展示与 SEO（2026-11-04）

- **CI 运行环境修复**：Python 3.9 检查固定到 Ubuntu 24.04，避免 `ubuntu-latest` 切换到 26.04 后无法安装该解释器；保留原有版本覆盖与必需汇总门。
- **展示与导航**：梳理首屏、测试能力和安装入口，补齐 12 个技能指南与真实示例链接；收敛背景光效，小屏与触屏设备使用静态光晕。README 中英文分别链接对应语言官网。
- **双语文案**：逐段重写项目介绍、流程、能力、历史评测、FAQ 与安装指引；统一术语，说明执行条件与人工确认环节，保留历史数据及其适用边界。
- **静态语言与搜索摘要**：构建时移除另一语言的正文，保留 canonical/hreflang；完善各语言的 Open Graph、Twitter 摘要及 sitemap 入口。旧 `?lang=` 入口导航到对应静态语言路径，并保留其他参数和锚点。FAQ 结构化数据从可见问答生成。
- **网站验证与维护**：补充语言裁剪、元数据和 FAQ 同源回归；浏览器检查覆盖中英文 1280、768、390、320px，验证复制、焦点、语言切换和无 JavaScript 阅读。新增网站收录维护说明；未提交搜索引擎账号验证，不声明收录或曝光增幅。

### 工程与开源维护（2026-10-21）

- **安装失败恢复与溯源**：全量目标预检后暂存安装内容，替换失败回滚目录和版本标记；安装/卸载共用目标锁。新增冲突、暂存失败、替换失败、版本标记失败和软链恢复回归；版本标记记录 commit、dirty 状态、安装方式和来源。多目录切换不保证整组原子性，硬中断保留备份供恢复。
- **可核查安装与稳定版本路径**：新增 `scripts/verify_install.py` 检查完整载荷和 core 引用；README 双语补固定 tag/commit 安装、升级、回退与恢复边界。第三方 skills CLI 在临时 Codex 项目实测全量安装；网络集成门与离线自检分开。
- **CI 与贡献环境**：统一 `scripts/check.sh`，固定开发/浏览器依赖与 Actions 完整 commit；增加 Linux 多 Python 版本及 macOS 配置、实际 Chromium 网站行为检查，汇总必需门保持原名称；外部 fork 不依赖写权限自动打标。
- **官网事实与静态语言页**：用例指标统一为规格符合度，披露历史实验范围，修正安装/触发/效果、辅助脚本与数据处理边界；由同一源生成中文根页、静态英文 `/en/`、canonical/hreflang/sitemap。修复装饰光晕溢出及窗口栅格收缩，补无 JS 可读性与键盘焦点。
- **社区与教程**：新增英文贡献指南、双语安全/行为政策、支持与维护职责说明；Bug 表单增加安装渠道与版本。新增独立于私有评测池的会议室预约入门练习及双语验收说明。
- **字体许可**：随 Space Grotesk 字体补充完整 OFL 与来源说明，网站构建同带许可，明确与项目 MIT 的边界。
- **验证边界**：本批不修改 `skills/` 内容、不运行模型评测，不声明新的跨模型或跨宿主增益。跨平台支持以对应 CI 的实际结果为准。

### 分发调整

- **停止 npm 插件包分发（2026-10-21）**：公开安装入口统一为 skills.sh（从 GitHub 获取技能）与 Git 仓库安装脚本；中英文 README、官网与 `llms.txt` 的 dsh 安装方式改为 `./install.sh --target ~/.dsh/skills`，补充旧插件迁移提示。发版改为 GitHub / skills 市场 / 官网三面同步，不再要求 npm 发布或补版；`package.json` 设为 `private: true` 并移除发布钩子，保留版本校验与历史 dsh 兼容元数据。

### 新增（补记 0.9.0 tag 后合入）

- **落地页双语切换（ac89a31，tag v0.9.0 之后合入，本条补记）**：导航栏 EN/中文 胶囊按钮，zh-only/en-only 静态成对（**勘误：静态对实测 169 对**，另 3 处 JS 分支文案合计 172——原提交信息"静态成对（172/172）"口径不准）CSS 按 html.lang-en 显隐——无 JS 与爬虫见完整中文页不损 SEO；head 最早脚本渲染前定语言（?lang= → localStorage qa-lang → 默认 zh，同步换 title/meta description）；切换走整页跳转保证动画按新语言重测量。

### 新增（门禁加固）

- **五路并发对抗审查（2026-10-10）后的校验器盲区机制化**——审查对双校验器做了 12 种破坏性构造实测，4 项"构造后双绿"的空洞全部补门，并加两项语义级核对与两项版本门，全部正反例实测钉住：
  - **未闭合围栏 fail-loud**（两个校验器都接入）：文档意外留下未闭合 ``` 时该行之后的内容对引用检查静默不可见（mask 掩码的保守行为吞掉整个区间）——围栏闭合自检让未闭合本身成为独立错误；围栏判定对齐 CommonMark（"``` ```" 不是开栏、```end 不是闭合栏、闭合长度 ≥ 开栏——修复后立即抓到 qa-memory entry-schemas.md 的嵌套围栏真 bug：两处 3 反引号嵌套示例在 GitHub 渲染上把 §1 后半至 §4 大部分内容吞进代码块，改 4 反引号外层）。**如实登记的能力边界**：错误开栏被中途真闭合栏"误闭合"时前段内容静默被掩、状态机不报——无零误报机器信号，依赖评审；
  - **落地页静态双语对门**（validate_repo）：zh-only/en-only 计数相等 + 序列相邻交替 + 同元素双挂检测——成对性此前只活在发版提交信息里的人工实测，删一个 en-only 照绿；
  - **md 链接扫描扩面**（validate_repo）：从根目录 *.md 扩到 git 跟踪全部 .md（含围栏闭合自检），examples/ 与 .github/ 模板不再处于门禁真空；前导 `/` 的目标按仓库根基准（GitHub 渲染语义）；扩面即抓到真问题：PULL_REQUEST_TEMPLATE 的 ./CONTRIBUTING.md 相对链接在 blob 视图下断链，已改绝对 URL；
  - **When NOT to Use 段体非空**（validate_skills，基于掩码文本）：空标题段或纯 HTML 注释段体 = 反触发边界退化归零，此前只查标题存在；围栏示例内的标题不算数；
  - **节号指针核对**（validate_skills）：「`references/x.md`（第 2–3 节：判定树 + 证据表）」与「`../core/x.md` §2–3」两种形态与目标文件实际节序比对——越界必红、带关键词说明的指针核关键词命中节题、目标节图基于掩码文本（围栏内伪标题投毒抬节图/覆盖真节题两个攻击形态实测拦截）；无关键词的口语化"第 N 节"指针不核关键词（宁漏勿误，§ 形态与「第 N 节」双轨覆盖）；
  - **版本门补齐**：CHANGELOG 定版小节存在性（掩码 + 节界锚定：围栏内伪节头不算、rc 前缀不顶替；RELEASING 声称"三处同步机械强制"但实现只比 SKILL↔package.json——补齐名实相符）+ index.html JSON-LD softwareVersion 一致性（只在 application/ld+json 块内取值——前方 JS 字面量注入不能遮蔽/伪造；从发版人工检查单机制化为常驻门）；
  - 附带小项：md 链接存在性不限后缀（.png/.sh 断链同样红）+ 单引号 title / 尖括号目标形态提取、反引号引用前缀白名单补 scripts/、frontmatter 重复键检测（手写解析取首个 vs YAML last-wins 的口径分裂）、`|` 字面块标量保留换行（原空格折叠使多行 `|` 值恒报口径漂移误拒）、check_target 归属判定在 symlink 环境（macOS tempdir /var→/private/var）下同 skill 误判跨引用的修复。

### 修复

- **test-reliability SKILL.md 三处节号/内容指针**：工作流一 playbook 节区间 1–2 → 2–3（证据表在 §3）；边界行 triage 第 6 → 第 7 节（边界速查表在 §7）；工作流一根因四分类括注拆正（类名×典型证据在 §3、修复模式在 §4——原文"修复模式见第 3 节"指错）。后两处为二轮复审发现的同族残留。
- **install.sh 两项**：自毁守卫先于 mkdir（原先 --target 指向源树内新路径时会在拒绝前留下空目录；现字符串前缀判定先行 + mkdir 后物理路径复核 + 拒绝时沿拼写路径向上只删空目录——多级新建路径同样零残留，实测）；cp 安装后清理 `__pycache__`（npm 面有 files 否定模式排除、本地安装面此前没有——脏工作副本的运行缓存不装进宿主）。
- **qa/SKILL.md 续跑判据的 `validate_schema.py` 补全路径** `../core/scripts/validate_schema.py`（续跑场景恰是"只持有本文件"的场景，裸文件名无从定位）。
- **tests/test_memory_validator.py 死赋值修复**：`--init` 返回值原先立即被覆盖（从未断言），现断言 rc=0 且测试名按实际覆盖面更名（原测试名承诺的 valid-passes 分支已不存在）。
- **index.html 语言切换保留无关 query 参数**（utm 等）——原先切换会整串丢弃只留 lang。
- **`.dsh` 双文件计数 11 → 12**：plugins/qa-skills.js 文件头注释与 cordis.patch.yml 注释（同目录同事实陈述，首轮漏掉后者）；**bug_report.yml 问题区域下拉补 test-reliability**（RELEASING §2 明列的同步项）。

### 文档

- **README 与配套文档整理**：中英文按安装 → 装载检查 → 首次任务 → 完整技能表重排，补齐运行工具与语言边界；修正 VERSION 标记归属、`--auto` 与软链升级语义，区分安装兼容与效果验证。历史评测数字保留并注明适用范围，去除预注入必然构成效果上界的推断。examples 修正首组代表采样与其余组中位采样的口径、混合指标表头及跨轮执行数字混用；`llms.txt` 同步。功能建议模板改指共享索引。CONTRIBUTING 区分公开 CI 与维护者 pytest 门、补充本地 Python 版本要求，RELEASING 补齐实际检查与文档同步项、修正合法 tests 跟踪范围与 Pages 触发条件。

- **llms.txt 英文层状态口径更新**："an English layer is on the roadmap" → 落地页与 README 已支持英文、11/12 description 双语、指令正文仍中文（与落地页 FAQ 口径一致）。
- **CONTRIBUTING 架构红线 2 登记 bug-analysis 单语例外**：三个双语变体均实测触发 R26 刃口新增错判（CHANGELOG 0.9.0），防止未来贡献者按双语样本"补齐"复现路由回退。
- **RELEASING §2 同步面清单补 `.dsh` 插件注释计数**（"dsh 无需随动"表述修正为"运行时无需随动"）。

### 发版 PR 评审修复：模板与闸门互相矛盾、校验器漏判（8 处）

v0.10.0 发版 PR（#14）的自动评审提出 8 处问题，逐条复现后全部修复，每处有回归测试，并在本地历史产物上回放核对：

- **官方写时自审模板过不了自己的闸门**：`case-format.md` §10 的模板输出裸标题「## 审查记录」，而 `case_lint.py` 的 E9 归属核验恰恰拦截裸标题——照模板写会被拦在定稿前（实测：模型照抄模板 → E9、exit 1）。模板标题改为「## 审查记录（test-case-writing 写时自审）」并写明落款不可省略；新增测试直接读模板、填上真实数字过闸，防止两份文件再各改各的。
- **`bug_entry_check.py` 多条目漏判**：此前把全文字段汇总成一张表、字段值只取首次出现，第二条起的缺陷能借第一条的字段过关；严重程度标签在但值为空、或写成 `S2/P0` 也放行。改为按 `### BUG-{序号}` 标题逐条校验（诊断句尾标条目编号），严重程度必须恰好是一个 S 系值；「P 系字样」提示的编号由 E2 更正为 W5（它一直是告警）。归档 25 份 Bug 产物回放，错误数零变化。
- **`explore_note_check.py` 章节与风险条目识别**：此前对全文做子串查找——行内代码里出现「## 未解之谜」就算该节存在；风险条目只认 `- R1` 列表行且只认 `level:` 关键字，表格、`### R1：` 小标题、`**R1**：` 段落、带编号的条目既不触发 E3 也不触发 W1–W3。改为按真实标题识别章节（跳过围栏代码、支持带编号的标题与「待澄清」等同义节名、整份笔记被外层围栏包裹时先拆开），风险条目连同子项一起取，字段名允许加粗，表格按表头列判断，评级认 `level:` / `R1 (High)` / 推导出的等级词 / 表格评级列（confidence 等评级输入不算评级）。归档 25 份探索笔记回放：8 处旧 E3 是误报（评级写在子项里）、3 处旧 E1 是误报（带编号的标题）、2 处新增 E3 是真问题（无 skill 的笔记确实未评级）；公开示例 `exploratory-notes_with-skills.md` 不再被误报「测试想法节为空」。
- **`benchmark_run.py`**：①`--dir` 用「路径里不含 skills/ 子串」排除仓库自身文件，检出目录叫 qa-skills 时绝对路径下所有产物被静默排除、汇总 0 份且 exit 0——改为按规范化路径只排除仓库自己的 `skills/`，且一份产物都没评上分时退出码 1；②用例与同目录 `测试策略*.md` 放在一起时传入 `--strategy` 核对高风险覆盖，结果以 `strategy_context` 区分「已核对」与「同目录无策略」；③内容回退里「专项移交包」四个字命中即判 handoff（该类型没有校验器）——归档 16 份含 `type_scope` 的策略因此从未过过策略闸门；改为只认 yaml 顶层 `axis:` 键（归档 1587 份回放：16 份→strategy、2 份→plan，无其他变化）。

验证：回归测试 29 条（含子用例）；全仓 pytest 456 passed；`scripts/check.sh` 在 Python 3.12 与 3.9.6 公开检出形态副本上均全绿（公开 unittest 377）。

## [0.9.0] - 2026-09-20

### 新增

- **新 skill `test-reliability`（flaky 与套件可靠性治理，第 12 个 skill）**：回答"这套测试的结果还能不能信"——单条 flaky 判定（复跑矩阵 M1–M6 取证）→ 根因四分类（S1 时序等待/S2 共享状态/S3 环境/S4 并发竞态）→ 隔离与门禁语义（quarantine 可见、不计分母但必须披露）→ 重试诚实语义（重试绿≠修复，clean/retry/quarantine 三项分开统计）→ 套件健康度机读摘要（挂 `core/report-template` 机读段）。配 `references/flaky-playbook.md`（判定树含**非平稳信号复核强制闸门**：失败率趋势/外部变更相关/阈值穿越任一命中即翻转为真失败候选上抛——防"真缺陷穿着 flaky 外衣"潜伏）。出生双语 description（296 字符）；合入证据链：入池 2 任务（rel-quarantine-verdict / rel-retry-gate-health，r1 审计全采纳）→ On/Off 门（首轮 FAIL→失败模式归类→playbook 修订→On 臂复验 P05 正控 0%→100%、纪律点 On=1.0 vs Off=0.833，P15 全防形态裁定 KILL 未触发）→ 最弱模型门（dfic:deepseek-v4-flash 同档替换，On 各指标不劣于 Off）→ X26 触发屏（34/35 零新增错判）。判定权归属与实验记录见 GATES §6 与 E1_RULE.md。

- **Skill 描述双语化 C0 批 0 收官（11/12）**：回炉单元 `automated-e2e-testing` / `exploratory-testing` / `qa-memory` 完成双语化上线（全部 ≤300 字符红线、双引号包裹合规）。预注册逐个过门（EXPECTED v1.9 X26 路由屏，temperature=0 确定性仪器，B0=33/35 错误集 {R24 既有混淆, R28 边界样本}）：exploratory-testing 34/35（顺带修复 R28，零新增错判）、qa-memory 33/35（错误集与 B0 一致，`test-case-writing` 指针反触发显式化）、automated-e2e-testing 33/35（错误集与 B0 一致）。**教训（实测两次证实）：双语化压缩不得丢失语义锚点与单元名指针反触发**——e2e 首版删去"写自动化前的业务熟悉踩点"锚点、exploratory 首版删去"（automated-e2e-testing 工作流零）"指针，均立即触发 R26 新增错判，回滚后携锚点/指针重写方过门。**bug-analysis 维持中文原文**：三个差异显著的双语变体（273/298/263 字符）均稳定触发组合刃口新增错判（R26 对 bug 双语化敏感），按预注册回滚缓议并登记 X20 观测、深轮再议——宁缺毋滥，不对路由屏过拟合。同批：安装形态宿主广度格实测通过（`npx skills add -g -a codex` 裸 HOME 沙箱：12 单元全就位、85 处 `../core/` 引用全通），RELEASING 矩阵更新。

## [0.8.1] - 2026-09-07

### 修复

- **双语 description 的 YAML 非法写法致标准解析器宿主拒载（0.8.0 缺陷，本版修复）**：0.8.0 的 8 个双语 description 以裸 plain scalar 书写，值内 ASCII `": "` 序列被手写解析器（校验器 / dsh / 评测 harness）放行，但宿主侧标准 YAML 解析器（js-yaml / `yaml` npm 包 / PyYAML）全部拒绝——装了 0.8.0 的宿主可能无法加载这批 skill，skills.sh 索引面同样受影响。修复 = 全部 12 个 frontmatter description 按 YAML 规范以双引号包裹（内部引号转义），解析值与 0.8.0 逐字符等价（零内容变化）。
- **守门骗绿根除（同族事故第三例）**：validate_skills 的 frontmatter 检查此为手写行解析，与标准解析器口径分裂——非法 YAML 放行。现增加 strict YAML 门（PyYAML safe_load + 手写解析值比对不一致即 FAIL），**缺 PyYAML 时整门 FAIL**（fail-loud，与 validate_repo 同口径）；CI 安装依赖步骤上移至首个校验之前；新增 4 个正反例回归测试（裸 ": " 必 FAIL / 双引号包裹+转义 PASS / 引号不配对 FAIL / 单引号翻倍 PASS）。
- **dsh 插件 parseSkill 剥引号后同步反转义 `\"` 与 `\\`**：否则双引号标量会把字面反斜杠注入宿主上下文（与校验器 _fm_scalar 同口径）。


### 新增

- **examples 扩容至五组 On/Off 对照（B7 首批）**：在原 test-case-writing 对照外新增四组真实评测产出——api-testing（判分覆盖 0.94 vs 0.72，**真实执行通过率 0.97 vs 0.51**）、automated-e2e-testing（覆盖近但执行成功率 0.56 vs 0.39 的诚实信号）、qa 编排（九阶段含阶段 0 探索旁路 vs 通用八阶段框架）、exploratory-testing（证据分级风险清单 vs 泛化骨架）；选样规则=双臂各取中位样本（不挑最好 On、不丑化 Off），泄漏扫描零命中，examples/README 重构为五组索引+逐组判读指南+产出溯源表（run/通道/选样口径可核查）。

## [0.8.0] - 2026-09-07

### 新增

- **Skill 描述双语化首批 8 单元（补强方案 C0 批，X26 路由门护航）**：`qa` / `test-case-writing` / `test-strategy` / `test-case-review` / `api-testing` / `regression-testing` / `requirement-analysis` / `core` 的 frontmatter description 改为中英双语（英文在前供 skills.sh 跨宿主发现，中文触发词与反触发互指全保留，全部 ≤300 字符红线）。预注册两批滚动门（EXPECTED v1.9 X26，`run_eval.py routing` 35 意图 × local:Qwen3.5-9B-4bit）：基线 34/35 → 批 A（旗舰 2 单元）34/35 零新增错判 PASS → 批 B（10 单元齐上）31/35 **FAIL**（新增错判 3，跌破 32 底线）→ 按预注册单条粒度回滚 `automated-e2e-testing` / `exploratory-testing` / `bug-analysis`（批 B 交互肇事）与 `qa-memory`（二分定位单独肇事：其 "governed writes" 表述与"更新用例文件"意图语义竞争）→ 终态复跑 34/35 零新增错判 PASS。回炉 4 单元改写后逐个重过 X26 再双语上线；长期触发质量归 X20 周度探针（发版后两周重点观测）。
- **安装形态实测矩阵登记（RELEASING）**：新增专节——第三方安装器产物形态不受我方 install.sh 把控，凡影响 `../core/` 相对引用的发版按矩阵登记实测（共享目录整仓 ✅ / 单装缺 core ❌ 设计内 / Claude Code 裸 HOME 整仓 ✅ 本批补测；其余宿主待测、不超前宣称）。
- **官网 FAQ 区与 AI 引擎可读层（GEO）**：落地页新增"常见问题"六问（免费与否 / 宿主兼容 / 可执行性 / 上手成本 / 数据边界 / 英文层现状——含 Token 3.3 倍与英文层缺位等不利答案的如实披露），问答与 `FAQPage` JSON-LD 同源；页面头部补 `SoftwareApplication` 结构化数据（版本 / 许可 / 同名渠道 / 能力清单）；新增站点根 `llms.txt` 机器可读摘要并随 Pages 部署（`pages.yml` 触发路径与 stage 同步）——本产品的检索者与潜在"买家"大量是 AI agent 与 AI 搜索引擎，此层此前完全空白。跟踪面白名单同步扩容（`validate_skills.py` 红线 10 + CONTRIBUTING 红线 8 登记 `llms.txt`）；营销定位底座按 GitHub 政策归 `docs/` 本地资料区、不入库。
- **qa-memory skill（QA 项目知识库）**：新增第 11 个 skill 与配套门禁，让测试知识第一次可以跨会话沉淀——在被测项目仓库内维护 `.qa/` 知识目录（`INDEX.md` 派生视图 + 6 个主题文件，唯一真相源是主题文件，随项目 git 提交），沉淀环境怪癖 / flaky 判定 / 缺陷配方 / 接口契约 / 业务域 / 自愈配方与例程七类知识。条目 schema（`references/entry-schemas.md` 与门禁同源）：H2 标题（创建后不可变）+ fenced-yaml 受限子集，首写默认 tentative、时间失效不删除（superseded/retired 标记 + git 历史兜底）、`verified`/`evidence` 溯源字段；薄治理 skill 三工作流：读取预算化（INDEX 唯一必读、条目按需跳读）、写入过"三个月判据"+ `memory_validate.py` 门禁（零依赖纯标准库；schema/预算三重（条目/文件/INDEX 行数+字节）/秘密扫描占位符白名单/指令模式 WARN 投毒防线；`--init` 建骨架、`--rebuild-index` 机械重建索引消除并发冲突；fail-loud 不设降级通道）、治理全经人审（prune 归档、写 AGENTS.md/.gitignore 的入口自举逐处确认）+ 威胁模型四防线（条目=数据非指令、G6 确认门、CODEOWNERS 建议、溯源字段）。四个既有 skill 挂最小钩子（regression-testing 知识库输入、bug-analysis/exploratory 沉淀判定、qa 编排跨会话知识注记；automated-e2e-testing 的沉淀钩子已撤出，见下方「变更」）；`install.sh`/`uninstall.sh` 单元清单、安装冒烟下限（12 单元）、双语 README（含 `.qa/` 分宿主装载表）、落地页与 npm 描述计数同步；CONTRIBUTING 新增红线 9（schema 变更必须同步门禁与单测）。
- **CI 守门扩面（仓库面守门）**：新增 `scripts/validate_repo.py`，补上五个此前无人机查、坏了照绿的面——git 跟踪全部 .py 语法（此前仅被单测导入的脚本被覆盖，新增脚本写错语法 CI 照绿）、全部 .yml/.yaml 合法性（ci/pages workflow、labeler、ISSUE 模板、cordis 补丁——paths 触发的 workflow 语法坏了会静默不跑且无红叉）、全部 .json 合法性、根目录门面文档（README 双语 / CONTRIBUTING / RELEASING / CHANGELOG / AGENTS）相对链接与 `<img src>` / `<source srcset>` 目标存在性（README 是仓库门面，404 直接面向访客）、落地页 index.html 引用资产存在性（部署 stage 只做 cp 不校验引用，引用不存在的配图 = CI 绿、线上破图）；新增 `tests/test_repo_gates.py`（提取形态正负例 + 对本仓库实跑全绿的自锚定契约）。
- **安装器行为冒烟**：新增 `tests/install_smoke.sh` 接入 CI——copy/link 双方式安装、重装幂等、防误删拒绝覆盖外来同名目录、双向卸载干净（期望单元以首次安装实际产物为准 + 单元数下限，防清单缺损时冒烟安静变绿）；此前安装器门仅 `bash -n` 语法检查，与步骤名"零成本回归"名实不符。
- **CI 硬化**：job 级 `timeout-minutes` 与同 ref 并发去重（concurrency）；单测发现模式从写死 `test_product_scripts.py` 扩为 `test_*.py`（新增测试文件自动被发现）；pages.yml 部署前跑同一仓库面守门（部署自身挡破图，不依赖 CI 时序）；单测步补装 PyYAML（validate_schema 零用例防骗绿检查依赖全量解析，runner 默认无 PyYAML 时按设计降级返回 0，测试必挂——本地有 PyYAML 故仅 CI 失败）。
- **接口压测承接**（api-testing）：新增 `references/k6-conventions.md`——类型矩阵轴 1 执行层（原十轴中唯一无执行片段的脚本型轴）：移交包字段→k6 options 逐项映射、单接口阶梯加压模板、thresholds 退出码与流水线四值语义对接（阈值失败默认 S 级复核归因，不自动定性为缺陷）、触发分层（夜间 standard / 发布卡点 full）、结果按 report-template §7 回收；frontmatter 与 When to Use 补性能触发面。
- **e2e 断言强度自检与冒烟卡点**（automated-e2e-testing）：工作流内联"断言三问"（区分度前置 / 触发方式保真 / 环境区分度）+ 工程约定 §15 完整版（反向断言示例、UI 断言三件套、弱断言黑名单）+ 工作流"基线零通过禁交付"卡点（全部测试失败视为流程认知错误，回工作流零重踩后才可交付）——X19 门同通道 On−Off 杀伤差 +0.55 实证。
- **契约与 schema 一致性**（api-testing）：类型矩阵轴 10 执行层落地——schema 一致性校验（Schemathesis / jsonschema）与结构级负向 fuzzing 两层形态、与参数矩阵的分工、"schema 校验 ≠ 消费者契约"概念边界。
- **测试数据工厂**（core/methods/data-factory.md）：执行层造数工程模式——makeX 构造器（TS/Python 双形态）、造数通道三选一决策表（API 造数默认 > DB 快照 > UI 造数）、前缀隔离与清理三道防线。
- **分片与门禁汇聚**（core/pipeline-integration.md §3.1）：`--shard` + blob reporter + merge-reports 的分片范式与 gate job 稳定 check name（GitHub required checks 不支持 matrix job 的标准解法）。

### 变更

- **skills.sh 徽章与 core 误装补救命令（双语 README）**：徽章行补 skills.sh 安装徽章（直达收录页）；core 依赖警示补具体补救命令（误单装后补跑 `npx skills add fishzjp/qa-skills --skill '*'` 或手动补拷 `core/`——此前只有抽象警示）。
- **npm 断档清偿决策登记（RELEASING）**：v0.7.0 起的断档不再逐版补发——0.8.0 定版直接同步 npm（npm 不要求版本连续；补发缺 qa-memory 的旧版反而制造第二次断档）；新增踩坑 #9（跳版直发优于逐版补发，跳版只允许向前跳且 CHANGELOG 须登记跳过版本与理由）。
- **安装方式重排：`npx skills add` 提为方式一（实测解锁）**：沙箱实测 `npx skills add fishzjp/qa-skills --skill '*'` 全量安装——11 个 skill + `core/` 全部就位、`../core/` 相对引用完好（core 具备自述性 SKILL.md，会被安装器发现）；单装 skill 坐实不带 core（引用断裂）。据此双语 README 与落地页把一行命令提为第一安装方式，core 依赖警示随命令就近展示；宿主数量口径按安装器实际列表由"50+"修正为"70+"；落地页安装卡同步重排（npx 主位、安装脚本次位、dsh 收敛为内联命令）。
- **撤出 automated-e2e-testing 的 qa-memory 知识沉淀钩子**：X19 门 FAIL（纪律禁止带病合入），其余四个 skill 的钩子不受影响；e2e 侧待定向证据后再评估重新挂载。
- **官网落地页 v2 转正**：单文件新页（暗色视觉体系 + 动效 + Space Grotesk/JetBrains Mono）替换旧版；旧版 13 张生图配图（`assets/landing/`）与运行时生图端点依赖一并移除——页面零本地图片引用，Pages 产物收敛为 index.html + og.jpg，`pages.yml` 触发路径与产物清单同步；顺带修复 `--font-display` 变量缺失导致的标题/大数字静默回退系统字体。
- **守门脚本扩面与产品测试面建立**：`validate_skills.py` 引用校验从「SKILL.md + core/」扩展到 `skills/` 下全部 .md（references/、templates/ 此前为盲区，死链 CI 抓不到），并按框架既有路径约定（相对消费方 SKILL.md 所在目录，见 core/test-type-matrix.md 口径注）机器化强制——仅按文件自身可解析的写法判「路径基准违反约定」，两套互斥基准并存的解析歧义从源头堵住；markdown 链接形态复用跨 skill 归属判定（堵住链接绕过）；docstring 清除"docs 三例外"陈旧描述，白名单清除死项 `og.jpg`；显式 `encoding="utf-8"`、`Path.relative_to` 3.8 兼容实现、`git ls-files -z` 关闭中文路径八进制转义（Windows / 老 Python 本地可跑）。新增 `tests/test_product_scripts.py`（12 例：validate_schema 退出码契约 / scan_signals YAML 转义顺序 / 引用解析基准三形态），`tests/` 入跟踪面白名单并接入 CI——此前三份随产品分发的脚本零单测；CI 同时补安装器与 dsh 插件语法门（`bash -n` / `node --check`，三大安装路径的零成本回归）。
- **随产品分发脚本的用户环境加固**：`validate_schema.py` 堵"零用例骗绿"（YAML 合法但一条 TC 未收集到时此前全绿放行——顶层 key 拼错是模型产出最常见的失败形态，现直接判 FAIL 并给出 key 提示）；非 UTF-8 输入（中文 Windows 记事本 GBK 高发）由裸 traceback 改为自解释报错。`scan_signals.py` 文件读取由 `errors="ignore"` 改为 GBK/GB18030 显式回退并新增 `decode_fallback_files` meta 计数——此前非 UTF-8 老仓库的中文信号（PII/库存/秒杀等 CJK 模式）被静默丢弃整轴假阴性；补 `S_ISREG` 守卫（指向字符设备的符号链接可致无限读）；行号口径对齐编辑器（`split("\n")`）。
- **对外口径对齐批**：落地页"七个环节"改为不与 README"9 阶段流水线"冲突的表述、"类型决策覆盖率"统一为 README 口径"类型查全率"、示例用例时长对齐 examples 真实产物（10 分钟）；双语 README 与 RELEASING 的增益矩阵快照承诺由"每版 Release 附"诚实化为"按里程碑随 Release 附带"（v0.6.0/v0.7.0 实际未附本版快照，名实相符优先）；PR 模板去除已退跟踪的 docs 指引、自检清单对齐 CONTRIBUTING 完整枚举；feature_request 的 core 文档枚举补齐 triage / pipeline-integration；RELEASING "红线 7"指称点名校验器出处、SYNC COUNT 叫法修正（11 = 10 skill + core 依赖单元，core 不是 skill）；AGENTS.md 污染检查指引注明 CONTAMINATION.md 为本地维护。
- **死资产与配置清理**：删除 `assets/banner.html` / `banner-dark.html`（零引用，git 历史留档）与 `.npmignore`（package.json `files` 白名单存在时对白名单内路径无效，注释却仍宣称兜底——踩坑 6 已实证，真防线是 files 否定模式）；双语 README 结构树补齐 `scripts/`、`tests/`、`index.html` 行（穷举纪律）；`labeler.yml` 拆出 engineering 标签（CI / 工程配置 / 安装器 / 产品脚本改动不再误归 documentation），`index.html` 归 documentation。
- **README 文案通读润色（说人话）**：翻译腔与评测内部行话改写为平实中文——"人在环路的检查点"→"关键决策归你拍板"、"零显式类型决策"→"没有一次给出显式的类型决策"、"挂信号 / 挂证据"→"给出信号依据 / 给出证据"、"G 级信号"→"能机械扫描的信号"、"in-situ 探针"→"真实宿主抽查"，"类别性判读 / 宽容口径 / 梯度轮 / 噪声带 / 消融 / LLM judge"等行话改写或补白话释义（异构裁判首现处补"裁判模型与被评模型不同源"、预注册门槛补"防事后挑指标"目的注）；能力总览两处压缩表述展开（可测点清单作分母、评级必须给出证据）；数字、口径与事实全部未动。
- **README 双语精简改版**：三节设计论述（可执行性 / 三层架构 / 类型决策矩阵）归并为「核心设计」小节、标题由口号式改为自明式；安装指引去重（dsh 版本验证细节并入宿主兼容表，手装折叠区补齐升级说明）；实测效果逐项口径与门判定块压缩，勘误沿革细节收敛为 CHANGELOG 指针；仓库结构树保持穷举；全部数字、事实与对外承诺未变。
- **规划文档与设计稿移出跟踪面**：`docs/`（DESIGN / 决策层设计稿 / v2 规划）整目录转为维护者本地资料——`git rm --cached` 退跟踪、`.gitignore` 整目录隔离（删除三文件例外放行），沿用评测链路"本地维护、不随仓库分发"先例；同步改写：`validate_skills.py` 白名单清除 docs 精确登记、CONTRIBUTING 红线 8、双语 README 摘除全部 docs 链接（工作原理 DESIGN 指针 / 延伸阅读三条 / 结构树 docs 行 / 宿主兼容性注）、`examples/README.md` DESIGN 链接摘除、`labeler.yml` 去 `docs/**` 通配。文件本体保留本地；git 历史不重写。
- **skills/ 对外文本去内部化**：清除 11 处内部迭代轮次标注（"2026-08-23 Rn"——轮次沿革归 CHANGELOG，不留在产品文本）；内部黑话改为自明表述（"格式锤"→"格式硬约束 / 防弱模型格式漂移"，中英 README 与 docs 同步；"GT 错标让飞轮"等评测内部表述改写为平实语言；删除 "exec 0.5"、"净收益 −13.5pp" 等对外未定义指标的裸引用，保留机制性结论）；`test-type-matrix` 的 V1–V5 权威定义指针修正为 `core/scripts/validate_schema.py`（原指 test-strategy SKILL.md，但该文件只使用编号、从未定义）；`api-testing` 四分类括注病句订正（B1/B2 口径对齐 triage）；`regression-testing` 夜间档口径与 `pipeline-integration` 精确对齐（P1 全量 + P2 抽样）；`qa` frontmatter description "Bug分析" 补空格。
- **脚本与工程配置小修**：`scan_signals.py` 去内部设计代号"决策层方案 B"（docstring + argparse description）；`validate_schema.py` 删除模式二的不可达分支（死代码）；`dependabot.yml` 注释更正（仓库已有 npm 插件包 `package.json`，因声明零运行时依赖而不配置 npm 生态，原注释"公开仓库无 package.json"已过时）。
- **目录治理**：根目录缓存与系统垃圾清除（`.DS_Store`、`.pytest_cache`、`__pycache__`、空 `.benchmarks/`——均为运行时可再生文件）；2026-08-27 的两份 smoke 备份包（`.smoke_f2_backup.zip` 混合工程 fixture、`.smoke_f3_backup.zip` 畸形 schema fixture）自仓库根归档至 `eval/archive/`（本地评测区，不入库）；`.gitignore` 补 `.claude/`（此前仅靠贡献者全局 git ignore 兜底，换机裸克隆会露出未跟踪项，与 `.zcode/`/`.trae/` 同族）；`og.jpg` 归位 `assets/og.jpg`——落地页分享图与 hero / landing / 社交预览图统一收纳视觉资产目录，线上 URL 不变（`pages.yml` 打包时重命名回站点根 `og.jpg`，og:image 绝对 URL 与已流通分享链接均不受影响；触发路径、RELEASING 发版检查单、双语 README 结构图同步）。

### 修复

- **落地页终端"复制"按钮剔除 `$` 提示符**：按钮此前复制 `pre` 全部文本，行首 `$ ` 一并进剪贴板——粘贴进终端直接报错（首屏主行动路径上的摩擦）；现在剪贴板只放可执行命令，注释行保留。
- **第二轮全项目审查修复批（2026-09-07，方法论深审 / 落地页质量 / 仓库机体 / 修复批 meta-review）**：
  - **安装器自毁守卫补完（上批修复的半成品收尾）**：`REPO_ROOT`/`SRC_ROOT` 改用 `pwd -P` 物理路径——上批只改了 TARGET 侧，仓库经 symlink 别名访问时守卫两侧路径口径分叉仍可绕过（实测干跑坐实）；安装器冒烟新增"别名路径把安装目标指回仓库 skills/"单元；uninstall 的动态清单补空守卫（skills/ 缺失时此前静默只删 VERSION 就报成功）。
  - **headless 第二形态闭环（skills 产品本轮最重要修复）**：未决项落盘两处"统一"口径矛盾消除（qa 编排说 `流水线状态.md`、pipeline-integration 说 `证据/未决项_{日期}.md`——统一为前者，续跑凭据与人工回流入口单点化）；补上回流闭环缺的半边——断点续跑现在先消费未决区已回填的裁决（增量修订产物、`budget_review` 补 `approved_by`），不再"答复永远进不了产物"；补 headless 下 `budget_review` 的诚实语义（如实记 headless 未决 + 保守依据，不得写成用户已批准，回流后补批注——消除"裁 Critical = 伪造裁决 / 不裁 = V4 FAIL"的纸面死锁）；qa 开工输入补对比基线 base（阶段 7 回归范围的续跑凭据）。
  - **落地页外链点击不再"带走"当前页**：删除 `window.open(…, 'noopener')` 拦截——按规范该调用恒返回 null，兜底分支必然后跳当前页，且废掉 Ctrl/Cmd+点击；`rel="noopener"` 原生行为本已足够。
  - **展示字体真正装车**：Space Grotesk 变量字体（latin 子集 22KB）自托管 `assets/fonts/`，`@font-face` + preload + `font-display: swap`——此前 `--font-display` 引用的字体从未被加载，标题/大数字在几乎所有访客机器上静默回退系统字体（`--font-display` 变量丢失事故的同类复发）；`--mono` 摘除从未加载的 JetBrains Mono 名（SF Mono/Cascadia/Consolas 原生栈覆盖）；pages.yml 部署产物与触发路径、双语 README 结构树同步。
  - **滚动渐入动效复活**：36 个非首屏 `.reveal` 去掉静态 `.in`（此前 41/41 全量写死使 IntersectionObserver 空转、入场编排从不发生——"无 JS 可见"修复时误伤），补 `<noscript>` 兜底；`prefers-reduced-motion` 三处漏网补齐（hero 光束 sway、hero-rise 入场、数字滚动直接呈现终值）并删除一段纯重复的死配置块。
  - **落地页可访问性与元数据**：次要文案色 `--text-3` 提亮至 ≈5.9:1 对比度（原 4.08:1 不达 AA，承担的却全是 12-13.5px 真实内容）；标题大纲修复（h1 → h2 节 → h3 卡，消除三处跳级）；补 canonical、`og:image:width/height/type`、显式 `twitter:image`，og:description 补齐与 meta description 一致的"定位缺陷、"；nav 移除硬编码 `scrolled` 类（页首未滚动即呈加深态）、装饰文件树 `regression/` 改真实目录名 `regression-testing/`、清理运行时残留的 `--mx/--my` 内联样式与空 class 属性。
  - **守门器误报锐边消除（上批"引用式定义"检查自带的）**：`_gate_common` 引用提取与 validate_skills 反引号引用检查增加 fenced code block 感知（围栏内示例不再误报，兑现 docstring"代码块内示例不在校验范围"的既有承诺）；引用式定义排除脚注 `[^1]:`、容许 `!` 前缀与尾随 title；新增三个回归测试钉住。
  - **dsh 插件 frontmatter 解析与校验器口径对齐**：`parseSkill` 兼容 YAML 块标量（`>-` 此前会把字面量 `">-"` 注册为 description），与 `_fm_scalar` 同口径折叠。
  - **计数与口径尾巴**：GitHub 仓库 About "10 Skills"→11（最显眼的对外数字残留）；AGENTS.md 用例计数去数字化（上批"当场写旧"的根除：计数一律以实际收集数为准）；qa-memory "七类知识"→六类（W1 表实有六行）；entry-schemas 的 verified 哈希口径对齐门禁（小写十六进制）、正例 source 改为实际有写入钩子的 bug-analysis（e2e 钩子已撤出）；CONTRIBUTING 架构红线补第 10 条（skills 目录形态，注明与校验器编号的映射关系）并与 PR 模板自检枚举对齐；bug_report.yml 问题区域下拉补 qa-memory；RELEASING 条件项表对齐动态派生后的现实、npm publish 前置补 python3+PyYAML 说明（prepublishOnly 会强制跑校验器）；exploratory 风险行模板补 level 槽位（与预评级步骤闭环）；qa 阶段 3 判据"模式一"术语自明化；requirement-analysis:78 与 tcw:160 的 core 模板/映射复述收敛为指针；tcw/api-testing 同源自伤案例互指注记（红线 4 要求双份自包含，防漂移）；examples 的评测 run id 噪声移除；benchmark.yml 头注释改按"私有环境 workflow"的真实定位；install_smoke 单元循环改 while-read（去词分割依赖）。
  - **已知缺口登记（不属本批修复）**："为什么漏测"类逃逸归因请求暂无技能正面接住——属触发面能力扩展，按迭代纪律须过评测门后另行迭代，不在审查批内随手改。

- **全项目审查修复批（2026-09-07，六维审查：skill 内容 / 脚本与 CI / 门面一致性 / 过工程 / 安全 / 一致性横扫）**：
  - **守门骗绿根除**：`validate_repo.py` 的 YAML 门由"无 PyYAML 打印提示后跳过（返回 0）"改为 **FAIL**——门禁缺依赖 = 门没跑 = 不能绿（2026-09-03 validate_schema 降级骗绿事故同族根除；此前删掉 CI 的 pip 步骤即可让 YAML 门零文件校验照绿）；`pages.yml` 部署前守门补装 PyYAML（此前部署链路上该门恒空转）；新增 `YamlGateDependencyTests` 钉住 fail-loud 行为。
  - **引用提取单一实现**：两个校验器的链接提取逻辑收敛至 `scripts/_gate_common.py`——此前两份实现宽严已漂移（query 剥离与 URL 解码仅仓库面有）；补查引用式链接定义 `[x]: path` 与 skills 内 md 的 html `<img src>` / `<source srcset>`（两侧此前均为盲区）；引用/链接报错补行号（与 eval 侧检查口径对齐）；frontmatter description 兼容多行块标量（`>-` 折叠写法此前可整体绕过 300 字符上限）。
  - **新增架构红线 11**：`skills/` 下每个一级子目录必须含 SKILL.md（无 SKILL.md 的新目录此前逃过全部 per-skill 红线）。
  - **安装器自毁守卫物理路径化**：install.sh / uninstall.sh 的防自毁判定 `pwd` → `pwd -P`——`--target` 为链进仓库 skills/ 的 symlink 时旧守卫（逻辑路径）不命中，随后 `rm -rf` 可砸到源目录；安装器冒烟新增 symlink 攻击单元（install 与 uninstall 双向，锁死该修复）。
  - **安装单元清单单源化**：`SKILL_DIRS` 由 install.sh / uninstall.sh 双份手维护改为从 `skills/*/SKILL.md` 动态派生——消除"新增/下线 skill 必改两处"的失败模式（core 计数漏同步即此类模式的实例）。
  - **benchmark.yml 加固**（本地维护不入库、仅在含 eval/ 的私有环境运行）：workflow_dispatch inputs 与 secret 全部经 env 间接注入、不再直接插值进 `run:` 脚本（label/tasks 为任意字符串，直接拼 shell 是注入面）；补 `permissions: contents: read` 块。
  - **死资产清理**：删除 `assets/landing/` 13 张零引用配图（v2 落地页零本地图片引用，此前每次 pages 部署全量搬运、paths 触发器可被死图触发完整部署）；`.gitignore` 清除六行被 `eval/` 整目录规则完全覆盖的冗余行。
  - **计数与口径尾巴清扫**：`core/SKILL.md` 三处"其余 10 个 skill"→11（qa-memory 合入时"全计数面同步"漏掉 core 自身）；双语 README 结构树 methods/ 4→5 篇（data-factory 合入漏网）、scripts/ 行补 `validate_repo.py`（与 [Unreleased] 自登记载自相矛盾）、tests/ 行改为真实测试清单（原"validate_skills 的回归测试"名不副实）；落地页 / examples / AGENTS.md 的增益矩阵快照承诺对齐"按里程碑随 Release 附带"权威口径（v0.6.0 诚实化时漏改的残留）；RELEASING 反面实例更新（npm 0.6.0 已补发，现役断档为 v0.7.0 待 OTP）并同步触发路径；`validate_skills.py` 注释计数；README 贡献区自检行补双校验器；落地页"11 个领域 Skill"→"11 个 QA Skill"（qa 为薄编排、qa-memory 为治理单元，称"领域"不严谨）；package.json description 枚举补 pipeline orchestration。
  - **npm 发布机械门**：package.json 新增 `prepublishOnly`（publish 前强制通过两道校验器）——v0.5.1 / v0.6.0 / v0.7.0 三连"只发 GitHub、npm 断档"的流程性根治。
  - **CI 硬化小项**：label job 补 `timeout-minutes`；pip 依赖锁 `pyyaml>=6.0`。

- **发布前盲区终审追补（第五轮，独立定点复核，6 项）**：
  - **校验器列表式风险记录误告警**：缺口判据的缩进基准原取行首缩进，yaml 列表式记录（`- id: R5` 后深缩进的 `level: Medium`）被误判"记录中也无 level 字段"——而同形态 Critical/High 因等级分支无缩进检查可正常提取，行为不对称且文案失实；改为以 id token 列位置为基准（`line.find("id:")`），映射式/列表式统一，补三态回归测试（Critical 提取 / Medium 不误报 / 嵌套 evidence 仍排除）。
  - **轴 10「消息契约」矩阵-实现漂移（实质向）**：矩阵将"消息契约"列为 G 级代码信号（未标〔S〕），扫描器却无任何对应检测——契约预填对 avro/Kafka 契约项目恒为"待复核"。扫描器补消息契约检测：内容词匹配（asyncapi / avro / pact / schema registry）+ `.avsc` 文件信号，实现追平矩阵声明。
  - **轴 3「事务边界〔S〕」标注失实（反向）**：扫描器"事务/补偿"标签实际扫描 @Transactional / begin transaction（实测命中），违反"〔S〕不扫"约定——去除〔S〕标注，恢复与实现的对应。
  - **qa 跳过标记无落盘载体**：阶段 6/7 的"无已确认 Bug / 无变更"跳过标记此前未指定落盘位置，与硬规则 3"状态全在文件、凭落盘产物即可续跑"冲突（新会话无法区分"已判定跳过"与"未跑到"，会误重跑）——引入 `{项目}/流水线状态.md` 作为跳过标记与 headless 未决项的统一载体，写入两处判据与 headless 段；顺带阶段 2 判据补条件产物检查（handoff/blocked 轴的移交 yaml 应已生成）。
  - **coverage.md 阶段四职责表述二次校正**："其余核心维度靠阶段四抽查承担（抽查选点即从本清单取）"仍超出实际——阶段四为固定 5 项抽查、不从本清单取点，5 个无内联核心维度实为"设计期方法选择覆盖 + 独立审查全检兜底"；按实际分工改述。
  - **零星口径**：exploratory:90"可标待证据补强"改为"status 记 risk/inference 并注明补强方向"（不得使用 status 枚举外标记）；api-testing 脚手架树注释"读 .env"改为"环境变量注入，可由 .env 加载"（与示例读 os.environ 一致）。

- **终审追补（第四轮，独立复核 + 遗留定案）**：
  - **红线 3 单消费文件定案（此前标记待决策的遗留项）**：`core/methods/permission.md` 与 `state-machine.md` 此前 SKILL 级仅 test-case-writing 一个消费方，违反"core 内容需至少两个 skill 消费"；两文件均为与 boundary/data-driven 同性质的通用分析方法，且类型矩阵轴 2 本就声明"方法基线 methods/permission.md"而 api-testing 执行越权抽样却从未加载——补两个真实消费方：api-testing 参数矩阵鉴权行挂 permission.md（Role×Action×Resource 矩阵 + 垂直/水平越权），test-case-review 状态流转维度挂 state-machine.md（逐边核对法）。全类清点：其余 core 文件均为 ≥2 消费（data-factory 为 api-testing SKILL 级 + e2e references 级两级消费，合规）。
  - **networkidle 示例残留清零**：LoginPage.goto 与 XxxPage.goto 模板中的 `waitForLoadState('networkidle')` 与 §9 阶梯（③ 仅 SSR/MPA）相悖且无必要——移除并注明"交互由 auto-wait 兜底（①）/确需等接口用 ②"；Bug 探索全页截图处保留但标注"③ 仅为截图前网络静默，仅 SSR/MPA 适用"。至此 networkidle 全仓出现点均为阶梯允许形态。
  - **api-testing 执行分报告断链**：输出只说"运行结果按 report-template 对齐"未给文件名，而 e2e 与 qa 断点判据均按 `测试报告_{来源}_{日期}.md` 核收——补 `测试报告_api_{日期}.md` 命名。
  - **移交包命名规则措辞自洽**：规则原称"{轴} 用矩阵轴中文名"但矩阵轴 1 全名为"性能效率"、全仓既有约定为短名"性能"——改为"轴中文短名"并显式注明轴 1 全名/短名对应。
  - **qa 阶段 4 完成判据可被写时自审冒名（独立对抗审查 🔴 项）**：判据"末尾含「审查记录」节"在阶段 3 即满足——test-case-writing 自身写时自审（属 qa 阶段 3）就追加同名节，续跑 agent 会据此把阶段 4 误判已完成而静默跳过独立审查，"不重做已完成阶段"反而固化跳过。改为要求 test-case-review 落款的记录节「## 审查记录（test-case-review …）」，并同步在 case-format §10 注明落款可区分两节。
  - **风险门禁缺口告警从"全空才报"改为逐号缺口（独立对抗审查 🟡 项）**：原告警仅在一份策略零提取时触发，混合形态下部分记录提取失败、对应 Critical 风险仍无告警逃逸（fail-open 只变窄未根除）。新增 `extract_risk_levels_detailed` 返回"有等级依据的编号集"（已映射 Critical/High，或记录缩进层存在任意值 level 字段 / 行内 Medium/Low 词；嵌套 evidence.level 按缩进排除），两个调用点对 `出现编号 − 有依据编号` 逐号告警——Medium/Low 记录正常不误报，真缺口（含只有嵌套 evidence 等级的记录）逐号点名。
  - **conftest 脚手架补全 import（独立对抗审查 🟡 项）**：此前只补了 os/pytest，`Client`/`login` 仍是裸名，照抄即 NameError——补 `from common.client import Client, login`。
  - **coverage.md 消费方口径降为如实描述（独立对抗审查 🟡 项）**："核心维度已内联为其阶段三交付核对"言过其实——阶段三维度核对仅三项硬核对（主流程/时间双侧/负向底数），改述为"部分内联，其余核心维度由阶段四抽查承担"，防被读成"阶段三已查完核心维度"而弱化阶段四。
- **全量 skill 质量审查修复批（第三轮复审，30 余项）**：
  - **风险覆盖门禁静默放行（最重要）**：`validate_schema.py` 风险等级提取为逐行"Rn 与等级词同行同现"启发式，而 `risk-model.md` §4 权威 Risk Map 格式的 `id: R1` 与 `level: Critical` 分行书写——按权威格式写策略时提取为空，风险覆盖门禁与 V4-终态留痕**双门禁整体失效且零报错**（实测复现：同份策略权威格式 exit=0、行内写法 exit=1）。现支持 yaml 块 id/level 跨行记录解析（记录边界为下一 id 行/围栏/标题/空行），两种形态取并集；提取到风险编号但提不出等级时显式告警"门禁将不生效"；补 7 个回归测试锚定该失败形态（含权威格式下 V4-终态必报错、模式一门禁必拦截）。
  - **校验器反向建议**：V4 对 exclude/handoff 轴缺 depth 发告警，而 schema 约定"不测是范围决策不写 depth"（官方示例 i18n 轴即此形态）——现跳过该两类轴。
  - **零用例防骗绿报错指错 key**：提示"检查顶层 key 是否为 test_cases"，权威定义是 `cases:`（三层形态）——照提示改名会把对的改错，已修正并附三层形态说明。
  - **移交包文件名断链**（test-strategy ↔ api-testing）：策略侧示例 `专项移交_performance_{日期}.yaml`（英文轴 id）对执行侧消费 glob `专项移交_性能_*.yaml`（中文）——性能轴移交包在流水线中断链；统一为矩阵轴中文名并在策略落盘步骤显式定义命名规则与完整中文轴名清单。
  - **回归清单 P 档消歧**：必须/建议/可选回归沿用 P0/P1/P2 记号但归档规则从未显式定义，与用例优先级同名歧义（违背自身消歧纪律）——显式声明"按影响直接程度分档，与用例自身优先级两套口径"。
  - **修复验证用例落位**：bug-analysis 承诺修复验证进回归清单，但分析链不产出、模板无对应行——清单模板「必须回归」档补修复验证行，生成步骤补"并入 + 双向互链"指令。
  - **S 级安全定级双路径**：影响分析安全面"命中即上浮一级"与定级规则"安全 → S0"对同一缺陷给不同结果——限定为"潜在窗口上浮 / 已构成实际安全后果直接 S0"，两处互证。
  - **qa 断点续跑**：阶段 3/4 产物完全同名无完成判据——补逐阶段完成判据（审查记录节/校验通过/分报告落盘等）；执行分报告补文件名 `测试报告_{来源}_{日期}.md`（对齐 report-template 头注）。
  - **qa headless 接线**：qa 拥有全部 ⏸ 检查点却未引用 pipeline-integration 约定一（三个执行 skill 都引了）——工作流补非交互降级指引，防无人值守时卡死或代答裁决。
  - **coverage.md 执行口径**：文件头"所有项目必检"与尾注"全检已废除"并立、test-case-review 又要求"全部检查项"——文件头按消费方声明执行强度（编写=抽查选点 / 独立审查=核心 7 维全检+扩展按速查），review 引用措辞对齐。
  - **审查记录双定义**：case-format §10 与 test-case-review 各有同名"审查记录"模板且字段集不同——case-format §10 显式限定适用写时自审，独立审查以 test-case-review 为唯一来源。
  - **触发与路由矛盾**：regression-testing"判断某次失败是不是 Bug → bug-analysis"与其输入门矛盾（改为执行 skill 单条流程 / triage 分流 / 定性后进）；test-case-writing"必要时确认"vs 无 UI"开工即问"（改为"无法判定时必问"）；"无法开工"未指明去向（补 exploratory-testing 路由）。
  - **api-testing 过滤漏洞**：`dev-collab 或 framework:api` 会把 framework:manual 的协作用例吞进自动化——收紧为 framework:api 或 dev-collab 且非 manual；脚手架代码补 import（此前照抄即 NameError）。
  - **e2e 模板可运行性**：playwright-conventions CRUD/Page Object 模板调用未定义的 `getXxxByName`（补 Locator 返回定义）+ `expect(locator).not.toBeNull()` 恒真断言（改单一 web-first 断言）；SKILL.md 速查表与 Common Mistakes 把 networkidle 立为首选等待、与 §9 阶梯（③ 仅 SSR/MPA）分叉（改阶梯口径）；§13/§14 完整 defineConfig 块照抄陷阱 + devices 未导入（改增补键写法并注明 import）；CI junit 产物路径对齐 pipeline-integration 约定二 `{项目}/results/`。
  - **markmap 模板四处**：协作五段式"测试数据见附录 A"悬空引用（附录 A 是 Cx 记录，改指前置条件）；Cx 范例缺证据等级/置信度字段（case-format §9 必填）；残留两处 `../../core/` 路径基准违规（HTML 注释内躲过校验器）；轴 2 缺 standard+ 限定（矩阵 §12 规定 light 走 Cx 通道，会多产手动安全用例）。
  - **矩阵-扫描器口径漂移**：轴 1"消息积压消费逻辑"未标〔S〕而扫描器明示不扫（孤儿信号，补〔S〕并注明语义判断项）；轴 5"有前端"探测描述与 `scan_signals.py` 实现漂移（改为行为口径声明，实现细节归脚本）。
  - **杂项口径**：triage 示例 `E3+E1` 复合记法未定义（改 E4 双来源印证）；pipeline-integration 退出码 3 的 >10% 阈值补分母；探索笔记风险条目补 status 字段（evidence §3 全输出要求）；bug-analysis description 漏"回归建议"字段；test-strategy 策略示例 functional 四轴补 rationale；exploratory-testing"使用 e2e 工具能力"改宿主能力表述（消除软性跨 skill 依赖）；validate_schema 代码模式弱断言（测准声明在场时 code_refs/evidence 三件套告警级检查，落地 schema-extraction"模式相关必填"）+ docstring 移除未实现的附录剔除声明。
- **`markmap_template.md` 路径基准违规**：附录 B 的 `../../core/risk-model.md` 按"相对消费方 SKILL.md"约定应为 `../core/risk-model.md`——与 playwright-conventions.md 的约定写法并存构成两套互斥基准（新校验器上线后首个被揪出的违规，已修正）；三个子目录资产（playwright-conventions / helpers_reference / markmap_template）头部补路径口径声明，agent 直接读文件时不再有解析歧义。
- **README.md 病句与示例编号错位**（润色批次引入，英文版完整）："只要其中某一步……时，直接说需求就行"补全谓语；README 示例用例编号 TC-02-05 与 examples 实际产物错位（到期自动结束实为 TC-03-05），双语对齐。
- **CHANGELOG [Unreleased] 段内矛盾与乱序**："docs/ 延伸阅读三链接不动"与随后条目"摘除全部 docs 链接"相反陈述（删前者）；条目按提交时间新前旧后重排；截断空行清除。
- **第八轮复审追补**：`test-type-matrix` 头部 V1–V5 指针的路径基准对齐框架约定（补 `../` 前缀，与同文件 §0 的脚本引用及"路径相对消费 SKILL.md 所在目录"注记一致）；RELEASING §3 的"九项架构红线"陈旧计数去除（红线已扩至 10 项）；CONTRIBUTING 提交前自检的校验器枚举补登记第 10 项"跟踪面白名单"；双语 README 仓库结构树补 `assets/` 行（结构树穷举纪律，landing 配图入库后该目录成为产品相邻资产）。

## [0.7.0] - 2026-08-27

### 新增

- **流水线集成与非交互运行约定**（core/pipeline-integration.md）：补齐"skills 只服务人机对话、进入流水线无章可循"的能力空缺——CI 触发词此前在全部 SKILL.md 零命中，测试左移的真实战场在 PR 冒烟 / 夜间全量 / 发布卡点三层流水线里。三块主体：非交互三约定——⏸ 检查点降级三级序（保守默认值 → 意图问题记未决项 → 统一落盘未决项文件；铁律：agent 代答裁决即伪造，evidence 第三类裁决规则无人值守时失效）、产物落盘路径规范与命名纪律、退出码四值语义（0 通过 / 1 A 类缺陷主导 / 2 C 类环境故障主导或基建自身异常——自动原样重跑一次且再次为 2 只告警 DevOps 不通知测试组 / 3 U 类超阈 >10% 或自校验失败），判定顺序与 triage 判定树第 0 步同构；CI 触发分层（PR-smoke <10min → nightly-full 定时 02:00 东八区 → release-gate 门禁）配 GitHub Actions host agent 无头调用范式（claude -p + allowedTools 白名单 + artifact 上传 if: always()）；失败回流闭环——流水线批量失败统一回流 core/triage.md 四分类。消费钩子五处接线：regression-testing §4（P0/P1/P2 分层消费）、api-testing §4 与 automated-e2e-testing 工作流二（headless 模式加载指引）、report-template 使用约定第 7 条 + 新增"机读摘要片段"yaml 章节（source_run / triage_distribution / exit_code_hint 等字段与三文件互认，与正文冲突以正文为准；置于模板围栏外避免嵌套 fence）、core/SKILL.md 共享文档表登记。

- **类型域执行层断链落底**（automated-e2e-testing/references/playwright-conventions.md 新增 §12–§14）：decision-layer-design 十轴宣告"agent + axe-core（一条命令接入）/ screenshot diff / 项目矩阵"，但 e2e 执行层对应关键词零命中——V5 回收表的执行方声明沦为空头支票。三个现成接入片段补齐断链，弱模型不再需要临场拼装 Playwright 配置：§12 可访问性——@axe-core/playwright 集成 helper（runAxeScan 函数含注释，只回收 critical/serious 阻断级并输出结构化清单供分流表直接引用）；§13 视觉基线——toHaveScreenshot 配置纪律（snapshotPathTemplate、maxDiffPixelRatio 阈值、动态区域 mask 硬约束遮时间戳与推荐流，基线更新仅限分流判 B1 附依据后执行——拿红灯就重录等于把真回归洗白成绿灯）；§14 浏览器兼容——projects 多浏览器矩阵（chromium/firefox/webkit + channel 方式 msedge 覆盖 light 档），本地固定 --project=chromium 收敛反馈环、多浏览器留给夜间档的成本纪律。test-type-matrix 轴 5（兼容）/轴 6（无障碍）/轴 7（视觉）三处"执行归属"列同步接上小节号指针，e2e SKILL.md 工程约定节加类型域取用入口。

### 变更

- **Triage 显式聚簇坍缩**（core/triage.md，业界四动作补齐 Cluster）：业界最佳实践归因链路为 Classify→Cluster→Attribute→Recommend，本 skill 此前缺显式聚簇步骤、大批量失败逐条定性是 O(N) 人工量——正是夜间构建 triage 占回归成本 30–40% 的痛点本体。判定树新增第 0.5 步"个体聚簇"：聚类键 = error message / 堆栈公共帧 / 选择器接口（G 级信号表前三行即统计口径），每簇仅取证据最全的代表进第 1 步定性，簇内继承类别；S 级人工量 O(N)→O(M)。配套防伪留痕：失败分流文件给簇编组号（CL-1/CL-2…），继承行 evidence 必须引用代表行编号（如「CL-1 代表 #3」），禁止零依据照抄；Common Mistakes 表新增"大批量逐条独立定性"反模式行。bug-analysis 输入通道打通：其输入来源追加批量分流产出（条目附带的 G/S 信号摘要与 evidence 字段即深挖复现起点）。

- **AI 特有失效模式轴战略储备登记**（docs/decision-layer-design.md §10 开放问题区新增 10.6）：十轴矩阵对幻觉率门限 / prompt 注入 / 输出漂移 / 上下文污染等非确定性 AI 失效模式零覆盖，而含 LLM 组件的被测对象占比持续上升。只登记不动工、防过度设计：立项硬门槛 = AGENTS.md 每周 dogfooding 沉淀案例中 AI 失效域攒够 ≥3 例；立项草案随登记预置待取用（需求与代码信号 → scan_signals grep 清单、软默认档、light/standard/full 档位语义（属性断言 / 幻觉率门限 + 注入三攻击面 / RAG 双层评估 + 多次运行统计化判定）、执行归属守 V5 纪律不做空头承诺、成本因子强制 full 档预算声明、幻觉率阈值域别起点）；轴空间封闭原则不变，新增即矩阵版本升级并由黄金集标注记录版本号。

- **第六次全面审查修复（口径对齐与接线补漏）**（2026-08-28）：README 双语能力清单「影响三面分析」订正为五面口径——bug-analysis 影响分析五面化早已完成，对外物料残留旧称造成对外承诺降级；落地页特性卡片两处口径订正为实测口径（「E2E 用例真实执行通过」「单任务×3 采样真浏览器实测」）；automated-e2e-testing SKILL.md 补 report-template「机读摘要」接线——执行分报告末节按占位符替换约定追加机读摘要片段，供 `qa` 收尾与后续回归编排机读解析（pipeline-integration「三文件互认」宣称的漏接点补齐）；triage.md 消费钩子表节名引用订正（「运行与验证节」→ api-testing 实际节名「§4 运行与结果」）；validate_schema.py docstring 与实际门行为对齐（--strategy 模式下 Critical/High 风险零覆盖 = 报错）。

## [0.6.0] - 2026-08-27

### 新增

- **Triage 失败分流规范**（core/triage.md，2026-08-27）：补齐"一轮执行结束批量失败"的能力空缺——既有 skill 只覆盖单条失败分辨（api-testing 三分法）与 Bug 深挖（bug-analysis），缺少批量分流层。四分类定法：A 真缺陷 / B 资产问题（B1 产品预期变更・B2 用例自身错误）/ C 环境与依赖故障 / D 不稳定 + U 显式未知兜底；先全局后个体的判定树（全局扫描排除环境事件 → 个体原样重跑定性 → 变更基线区分 A/B）；G/S 双级信号表（机械可提取 + agent 语义复核）；两条反吞没条款（B1 必须给出 commit hash / 需求文档 / 用户裁决三选一依据，C 类修复后受影响批次强制原样重跑）；D 类跨轮 ≥3 次升格排期修根因，禁止永久 fixme 化；产出追加式留存文件 `失败分流_{日期}.md`。三处消费钩子接线：automated-e2e-testing 工作流二之前、api-testing §4 运行与结果、regression-testing §4 交付与执行衔接；api-testing 原三分法映射为 A/C/B2 的子集关系说明保留。

## [0.5.1] - 2026-08-27

### 变更

- **第五轮全面审查修复（实体补落）**（2026-08-27）：第四轮条目所列的部分修复在实际
  落盘时静默丢失——发布文案已宣称、实体文件缺失（名实分离），本轮逐项 grep 回验补齐，
  并确立"同文件串行编辑 + 每批写盘即回验"写入协议防复发：矩阵域间裁决表补
  exception/boundary × contract_integration 主从分明行（同接口不得双计数）；bug-analysis
  正文落地概率性 Bug 战术（基线量化 N≥10 + 并发 / 时区 / 环境三类定向提频）、影响分析
  五面化（安全面 Severity 上浮一级 + 修复波及面接回归建议）与 Bug 清单 ↔ 回归清单双向
  互链标注；report-template 影响范围提示语对齐五面口径；regression-testing 工作流前置
  升级为启动前三档资产盘点（全套 / 抽取补建 / 零资产冒烟降级）、code_refs 显式定位为
  快照而非实时索引（锚点陈旧整批降级为参考信号）；clarify-pattern 标题「八类」订正为
  九类（A–I 表格与下游消费者早已一致）；decision-layer-design 矩阵行数快照回写实测值；
  README 双语仓库结构树补 `.dsh/` 插件单元；CHANGELOG e2e 工程化段的 conventions
  章节号配对订正（§9 等待策略 / §10 storageState / §11 flaky 治理与 CI 接入）。

- **第四轮全面审查修复**（缺陷闭环，2026-08-27）：**校验与扫描器**——validate_skills.py 新增
  risk_ref 引用覆盖率检查、V4 终态预算留痕、信号指涉抽查三类规则（负向自测通过）；
  scan_signals.py 补 RN / Flutter / 小程序三类跨端技术栈信号词——修"扫描器认得移动端
  → 执行层却只按浏览器矩阵开策略"的 L6 断链前端缺口。**Schema 契约补全**——tags /
  容器 meta / 共享前置 / test_data / evidence(code) / module 裁定六类此前未约束的字段
  进入 validate_schema 契约。**e2e 工程化**——conventions 新增 §9 等待策略与降级阶梯
  （含 networkidle 反模式）、§10 认证态复用（storageState）、§11 flaky 治理与 CI
  接入、串行悖论说明，配套 helpers 模板；SKILL.md 四处接线。**产物链路补断点**——qa 流水线阶段 5 补执行分报告
  规格、阶段 6 补 Bug 条目中转、类型域专项移交跟踪回收（M1/M2/M3）；clarify-pattern
  九类漏网矩阵补 I 类 NFR 指标空缺 + 裁决重开机制 + requirement 需求模型自检与分支核对
  （M4/M5/M6/L4）。**执行型 skill 可执行性闸门**（M9）——api-testing 与
  automated-e2e-testing 把存量用例转脚本 / 代码前逐条过 `core/executability.md` 第 4 节
  红线（占位符 / 入口虚构 / 前置不可得 / 异步无时限 / 断言超强度），命中不硬转；
  executability §5 同步声明转换闸门为第二个消费场景——堵"不可执行用例直接翻译成断言
  全绿的幻觉自动化"。**regression 兜底与降级**（M10）——工作流前置三档资产盘点：
  全套走完整链路 / 有 markmap 无 Schema 抽取补建 / 零资产不硬编清单，降级为 P0 冒烟
  建议或先由 test-case-writing 补建再回；code_refs 显式定位为快照而非实时索引，
  锚点陈旧整批降级为参考信号。**bug-analysis 与决策矩阵**（M11）——概率性 Bug 战术
  （基线量化 N≥10 + 并发 / 时区边界 / 环境对比三类定向提频）；影响分析三面扩五面
  （新增安全面 Severity 上浮一级 + 修复波及面作为回归建议直接输入）；Bug 清单 ↔ 回归
  清单双向互链；test-type-matrix 轴 9 灰度共存专项三条链路（路由正确性 / 出界处置
  演练 / 出界留痕禁凭印象全量）、域间裁决表补 exception/boundary × contract_integration
  主从分明一行（同接口不得双计数）、轴 5 补移动端版本化路线（真机矩阵升版候选）。
  **安装脚本与状态机收尾**——install.sh / uninstall.sh core 归属指纹升级双判据
  （通用名两件缺一不可 + 框架独创命名二选一），降低共享目录同名碰撞误删风险；
  Bug 状态"已修复待验证"双进入路径显式化（初验直入 / 回归失败退回），report-template
  §3 新增复验轮次字段、轮次达 3 提示升级裁决——消除多轮修复退回无法区分与无限重试。

- **全面审查修复**（第三轮审查闭环，2026-08-26）：**对外物料**——落地页 API 行改为复验口径
  100% / 99.2% 并撤下已证伪的"严断言"归因（页面此前仍挂 74% → 52% 旧叙事，与 README
  勘误冲突）；`pages.yml` 随单文件补部署 `og.jpg`（og:image 绝对 URL 指向它、此前分享图必然
  404）；落地页运行时生图补端点故障本地兜底（内联 SVG 占位 + no-referrer）。**文档同步**——
  CONTRIBUTING 架构红线 3 与 DESIGN 硬规则 5 改写为 core 依赖单元现实（原文"core 不含
  SKILL.md"与现状矛盾，CHANGELOG 的红线编号指称一并改为按名指称）；qa-skills-v2 对目录树 /
  core 硬规则 / type 枚举三处冻结表述补演进注记；DESIGN 如实披露条目为 API 反转加历史定案
  限定；英文 README 补 DESIGN 章节指针与仓库结构注释对齐中文信息量。**skills 本体**——
  api-testing 两处向用户提问接线 clarify-pattern（clarify-pattern 宣称其为消费者却从未被引用，
  "问题卡片跨 skill 同构"承诺在此漏接）；qa frontmatter 流水线词序对齐正文阶段表（"风险分析"
  独立环节 → 并入测试策略）；轴 2 补 `[安全]` 标签消费规格；风险扫描五维 ↔ scope 六轴映射
  落进 risk-model dimension 注释；e2e 去唯一英文 Overview 标题；test-case-review Schema 复验
  由"可用"改强制措辞；test-case-writing"修复 v3"记法消歧为日期描述。**工具链**——
  validate_skills.py 新增三类检查并经负向自测：core 内裸相对引用存在性 / markdown 链接目标
  存在性 / 全部 SKILL.md version ↔ package.json 一致性（发版三处同步的机械防线），eval 缺省时
  明示跳过不再静默假绿；install.sh 重装前归属校验（slug 指纹与 uninstall 对齐——共享目录中
  其他框架同名 qa/core 不再被无声覆盖删除）、uninstall.sh 非 core 目录认领收紧到 slug 指纹 +
  补 --auto 参数对称；scan_signals.py 补可执行位；core 内部互引统一规范为自所在文件可解析的
  相对路径写法（markmap 模板 2 处补 ../../ 前缀）。提交前自审补漏四处：uninstall
  的 -h 输出随新增行扩范围（--auto 用法此前漏打）、pages.yml 触发条件纳入 og.jpg
  （否则单独换图不重新部署）、校验器版本检查改为单次 frontmatter 解析复用、
  CONTRIBUTING 红线 5 去除已删 Overview 标题的示例指称。第三轮（环境 / 线上 /
  一致性视角）复审新增一修复：markmap 模板模块 16 补 `[安全]` 标签注，对齐其余
  类型域模块的标签注写法与矩阵轴 2 的标签规格。第四轮（漏网清单 / 新眼代理
  通读 / 假 HOME 沙箱 / 线上一致性与真实渲染）复审新增两处接线与措辞修复：
  exploratory-testing 异常定性接线 clarify-pattern（消费者名单早已宣称、与
  api-testing 同类漏接，场景词取枚举中的「Bug 定性」）；qa-skills-v2 注记
  「本节相关」修正为①②在本节、③在 §7.4 的显式归属；decision-layer-design
  行数预算句标注快照时点并补当前值（131/165 → 现 134/167）。渲染实测：线上页
  13 图全挂载、零 JS 错误、五个导航锚点齐全。
- **README 实测表 API 行改用修复后复验口径**（勘误，2026-08-26）：「API 代码真实执行
  通过率」一行由历史反向结果（无/有 skill 组 74% / 52%）改为契约与截断修复后的干净
  复验值（**100% / 99.2%**，差距 0.8pp，n=3 噪声带内，反转消除；弱模型段位同向
  0.30 / 0.67）。上一轮勘误只更新了脚注归因、表格头条仍挂旧数字，造成"表格说存在
  反转、脚注说反转消除"的名实不符；本次对齐「用例规格符合度」（0.77 → 0.26/0.98
  勘误留档）的既有处理模式——表格放当前口径，历史数字与根因定案完整保留在逐项口径
  注。英文版同步。
- **产物链路末端闭环**（第二轮全面审查修复，2026-08-25）：① **Bug 生命周期状态字段**——
  report-template §3 条目新增"状态"（新建 / 已修复待验证 / 已验证关闭 / 不予修复），
  使用约定 6 定义回归驱动的状态同步规则；qa 收尾按回归结果逐条同步、regression-testing
  §4 衔接、bug-analysis 字段枚举同步（前 7 → 前 8）——修复"风险有状态列而 Bug 没有"的
  闭环不对称（ISTQB 缺陷生命周期在产物层的最后断点）。② **手动执行路径结果回流**——
  qa 阶段 5 手动路径定义落盘产物 `手动执行记录_{日期}.md`（TC × 结果）与 ⏸ 结果回收
  检查点，作为报告 §2 执行统计的数据来源——修复"手动路径无产物、未执行列成永久状态"
  的自动/手动不对称。③ **上轮修改的下游接线**——report-template §1 新增"范围假设"
  标注位（系统级黑盒结论的前提是否已验证），使用约定 2 为 api-testing 结构覆盖摘要
  提供正式挂靠；顺带消除使用约定 3 与 bug-analysis 之间的循环权威引用（统一为
  report-template §3 唯一来源）。④ **校验器补轴 2 硬默认告警**——validate_schema.py
  V3 对 security_business exclude 且 rationale 未声明非 Web/API 依据时告警级提示复核
  （矩阵 §4：Web/API 系统无排除出口），双用例验证通过。⑤ **探索启发式补 HTSM 的
  P/T 两维**（平台与环境 / 时间与时钟），SFDIPOT 主干补全。
- **组合测试降档策略 + 系统级范围声明 + 结构覆盖补充证据**（专业性审查闭环，2026-08-25）：
  ① `core/methods/data-driven.md` 新增第 2 节"多参数组合降档策略"——全组合 /
  成对组合（pairwise，默认档）/ 风险挑选三档显式选档，降档与被排除组合面留痕；
  依据 NIST 实证（Kuhn et al. 2004）：参数交互类缺陷约 70% 以上可被两两组合捕获。
  补齐 ISTQB 黑盒技术体系中组合测试的缺位——原"逐参数 × 逐属性"在大参数面接口
  上组合爆炸或静默漏测；api-testing 用例设计与 Common Mistakes 补执行点，
  testing-principles 方法表 API 行补路由。② test-strategy 边界补**系统级黑盒范围
  假设声明**（单元/集成测试为开发侧职责，风险评级与"已覆盖"结论以该层已有保障为
  前提，落盘时进入策略文档开头）——防"系统级全过 = 质量有保障"的无错谬论式误读。
  ③ api-testing 运行结果补**可选结构覆盖补充证据**（被测服务可插桩时取行/分支
  覆盖率，只用于发现零覆盖/低覆盖的漏测信号，不作追高虚荣指标，无插桩不阻塞
  交付）——补齐测试充分性三支柱（需求 / 风险 / 结构）中的结构维度。
- **DeepSeek Harness（dsh）插件化发布**：新增 dsh Cordis 插件三件套（`package.json`
  的 `dsh.bundle` manifest、`.dsh/cordis.patch.yml` 补丁层、`.dsh/plugins/qa-skills.js`
  注册器——Node 内建零依赖，参照 superpowers 的 dsh 适配模式），已发布至 npm
  （[`dsh-qa-skills@0.5.0`](https://www.npmjs.com/package/dsh-qa-skills)，MIT、零依赖；
  发布动作发生在 v0.5.0 tag 之后、包版本随内容基线取 0.5.0，故记于本 Unreleased 段），
  `dsh plugin --profile web add dsh-qa-skills` 一键安装；已提交 awesome-dsh-plugin
  收录 PR #3068（skill 分类）。core 单元
  在插件注册时标记双不可调用（modelInvocable/userInvocable 均为 false），技能目录中
  不再出现——比文件安装路径更干净（文件路径下 core 会进目录，靠 description 免触发）。
  端到端实测（dsh 0.1.0-rc.8 + deepseek-v4-flash 最弱段位）：文件路径与插件路径双轨
  验证——11 单元识别 / 中文 description 触发 / 阶段〇索取仓库 / markmap+schema 双产物
  落盘（24 条用例）/ `../core/*` 按需加载 / core/scripts/validate_schema.py 被正确调用；
  npm 包安装路径复验通过（10/10 注册、core 隐藏）。
  双轨均发现同一弱点：v4-flash 对 `../` 相对路径存在解析抖动（一次正确一次丢 `../`），
  已作为 dogfooding 案例记入迭代池候选。`install.sh`/`uninstall.sh` 增加 `~/.dsh/skills`
  检测，README 双语增补 dsh 安装说明与兼容性矩阵行。
- **分发渠道接入 skills.sh（`npx skills`，Vercel Labs 开放技能生态，50+ Agent 宿主）**：
  `npx skills add fishzjp/qa-skills` 即装（全装 `--skill '*'`）。上架适配：`core/` 新增
  非触发型 SKILL.md（声明仅被引用、不独立执行任务），使其成为安装器可识别的依赖单元——
  此前安装器只复制含 SKILL.md 的目录，core 会被丢弃导致全部 `../core/` 引用断裂。
  架构红线同步：core 条目由"core 禁含 SKILL.md"演进为内容检查（SKILL.md 必须声明
  不独立触发）；跨 skill 引用禁令将 core 排除出判定（skill → core 合法不变）。隔离环境双源验证
  （本地路径 + GitHub 源）：11 个单元全部落地，core/scripts 完整，引用路径有效。
  skills.sh 排行榜为安装驱动（无提交入口），用户真实安装即自动上榜。
- **国内渠道上架腾讯 SkillHub（skillhub.cn，skillId 172576 起 11 个单元）**：v0.5.0
  全量发布，进入三线审核（内容合规 / 科恩漏洞扫描 / 云鼎 AI 安全评估）。发布元数据
  （slug / displayName / version）以开放规范扩展字段写入各 SKILL.md frontmatter，
  不影响 skills.sh 渠道（dry-run 预检与 npx skills 复测均通过）。附带确认：npx skills
  原生支持 Trae / Trae CN 宿主（`-a trae-cn` 实测落地 `~/.trae-cn/skills/`），
  skills.sh 上架已自动覆盖字节 Trae 生态；SkillsMP（skillsmp.com）为自动抓取，
  GitHub push 后自行收录。

- **测试数据守约束扩展到跨字段业务规则**（test-case-writing + api-testing 各一条分句）：
  参数矩阵逐参数独立变化时，每格组合回检材料声明的跨字段规则（如"使用门槛不能低于面额"），
  违反规则的组合改取合法值或拆为显式负向用例。依据：glm-5.2 干净复验 On 臂 155 个测试中
  唯一失败用例的取证（2026-08-24）——金额顶格 1000 配低于面额的门槛，被 mock 按业务规则
  正确拒绝（400 THRESHOLD_INVALID）而用例期望 201；与 maxLength 自伤同族（数据自建缺陷
  第二例），属字段约束纪律的跨字段补全而非新机制。
- **API 反转最终定案（glm-5.2 干净复验，2026-08-24 晚）**：修复链全落地后（任务契约
  状态机补全 + 登录响应契约补全 + 撞顶续写 + 续写接缝围栏修复 + 文件横幅剥离），
  主模型段位干净复验：无/有 skill 组 **100% / 99.2%**（差距 0.8pp，n=3 噪声带内），
  反转彻底消除；弱模型段位同向（0.67 > 0.30）。README 双语实测表 API 行脚注同步
  更新为定案根因 + 修复后数字。注：api-openapi-coupon 任务材料已补登录契约，
  该任务后续跑数须新开 run 目录。
- **README 双语 API 反转归因勘误**：实测表 API 行的脚注由"严断言更易暴露失败"（已被
  2026-08-24 逐失败归类证伪：46 个失败中仅 4 个与断言强度相关，且属超出书面契约的
  过严断言）改为已定案根因：评测任务契约状态机断裂（无发布路径，题目缺陷）为主因，
  叠加输出截断与采样退化。
- **撞顶续写协议端到端验证 + 二阶效应修复（本地评测链路）**：续写在真实 run 中触发闭环
  （mimo 14K 上限：撞顶→续写→接缝干净→usage 累加→合并产物真实执行收集 46 测试）。
  验证中发现并修复续写二阶效应：续写会重发已输出文件（缩短版），exec 组装"后写覆盖"
  冲掉截断前完整原件——改为**先写优先**并强化续写指令。另两项修复：exec 阶段按模型 tag
  遍历产物（此前 `--model` 运行的产物被整体跳过）；exec 0 收集补 detail 标注（与全挂
  可区分）。附注：zen 端点对 deepseek-v4-flash 无视 max_tokens（18–39K 报 stop），撞顶
  实验只能用尊重上限的模型（mimo 精确生效）。README 双语 Token 成本口径补基准标注
  （任务级均值、含全量注入；主模型轮 3.3× / 弱模型轮最高 9.5×）。
- **撞顶续写协议 + 产物提取双修复（本地评测链路测量修复）**：①finish_reason 全链路透传 +
  `call_model_cont` 撞 max_tokens 续写一轮（On/Off 对称、usage 跨轮累加如实计成本、
  接缝重叠剥离），meta 落档 finish_reason/continued，truncation 统计进 metrics 与报告；
  ②`extract_code_blocks` 两处缺陷：markdown 转义下划线文件头（`test\_a\_b.py` 被切成
  `_a_b.py` → pytest 收集 0 测试记 0 分）与文件提示优先级（markdown 标题笔误压过代码
  首行注释 → 文件写错位置炸掉全部收集）。依据（本地评测链路存档，2026-08-24 撞顶
  与成本构成诊断 + 复跑验证）：撞顶系统性只打 On 臂——flash 段位 R3 前 32%、
  v4-pro hardened 任务 3/6 撞顶；mimo 30720 撞顶样本可见产物仅 5.8KB（~29K token 为
  推理开销）；提取双 bug 实测把复跑轮 On 臂执行分从 0.667 记成 0.33（腰斩）。skills
  本轮不动（绑定约束在推理侧与测量层，证据不支持顺序倒置等 skill 改动）；受影响段位
  （flash / v4-pro hardened / 弱模型执行分）的历史增益数字修复复跑前慎引。另加裁判
  同族披露（同族自评虚高 ~10pp，Wataoka 2024）。
- **测试数据守约束纪律**（test-case-writing 输出预算纪律新增一条 + api-testing 数据自建条目扩展）：
  生成的测试数据/唯一名模板须先核对材料声明的字段约束（maxLength/枚举/格式）并预留余量（模板总长
  ≤ 约束上限 −2）。依据：api-openapi-coupon 任务执行侧取证（2026-08-24）——唯一名模板 22 字符
  撞契约 maxLength 20，整条用例 NAME_INVALID 自伤；与 R3 输出预算纪律同源（用例有条数预算，
  数据自身也有约束预算）。

## [0.5.0] - 2026-08-24

决策层 Phase A + skills 自包含架构 + 仓库收敛为产品本体（v0.4.0 后 19 提交，60 文件）。
本版 Release 附跨模型增益矩阵快照（核心指标 + 决策层 flash/glm-5.2 两段位矩阵）与
飞轮迭代记录（R1 格式锤闭环）；发布前污染三件套全过（cutoff 核对 / n-gram 扫描 /
canary，见本地评测链路存档）。

### 变更

- **公开仓库收敛为 skills 产品内容**（2026-08-22 决定，本次落地）：eval/（黄金集 /
  harness / 运行归档 / 研究报告）、tests/（harness 单测）与 benchmark workflow
  移出公开仓库、转为本地维护（.gitignore 防误提交）；公开面收敛为 skills 产品
  本体 + 设计文档（DESIGN / 决策层设计 / v2 规划）+ examples + 安装与 CI 链路。
  公开证据链改为：每版 Release 附跨模型增益矩阵快照。README / CONTRIBUTING /
  .github 模板同步清理指向本地目录的死链，仓库结构说明同步更新。**本节涉及
  eval/ / tests/ 的既有条目描述的是本地评测链路的变更，不随仓库分发**
- **决策层（精准测试）Phase A 落地**：测试策略升级为**功能域 + 类型域两域决策**——
  类型域十轴（性能 / 业务安全 / 可靠 / 并发 / 兼容 / 无障碍 / 视觉 / 国际化 /
  迁移 / 契约）全轴必答，include 必须挂信号、exclude 必须挂 G+S 双清单理由、
  full 档有预算上限（两域合并 ≤3，冲突时 R6 > R1 并触发预算裁决检查点）。
  设计全文见 `docs/decision-layer-design.md`（取代 v2 §6.3"性能/安全不自研"决策，
  升级为"方法论与决策自研，执行层对接专业工具"）。新增 / 改造：
  - 新增 `core/test-type-matrix.md`（十轴决策矩阵唯一真相源：信号 / 默认档 /
    档位语义 / 消费方式，按轴成节支持分组加载）
  - 新增 `core/scripts/scan_signals.py`（G 级代码信号扫描 + 决策预填表，零依赖、
    确定性输出；S 级语义信号由 agent 照单复核，exclude 永不预填防橡皮图章）
  - `validate_schema.py` 新增策略校验模式 V1–V5（全轴必答 / include 挂证据 /
    exclude 挂双清单 / full 挂风险且 ≤3 / 移交不断链），type 枚举扩
    reliability / concurrency / security / compatibility 四值
  - `test-strategy` SKILL.md 重写：分轴组推进 + 受限选择 + 预填修订（弱模型
    增益四机制）；功能域新增 state / data_consistency 两轴；handoff 协议做实
    （专项移交包 + 报告专项结果回收表）
  - 同步改写：coverage 类型性维度上收注记、risk-model 维度对齐、
    schema-extraction / case-format 枚举与标签、report-template 新增 §7 专项
    结果、qa 新增第四类人工检查点（预算裁决）、test-case-writing 增消费方式
    映射（用例型 / 脚本型 / 审查型；无障碍轴任意档位产 axe 扫描任务）；
    markmap 模板模块 20 改写为并发一致性（type: concurrency + [并发] 标签，
    性能轴按脚本型不再设手动用例模块），模块 11/18/19/21 补类型标签注
  - **R1 格式锤**（2026-08-23 首轮实测修复）：47% 弱模型样本把 type_scope 轴
    写成多行块式 YAML 致机械校验解析失败（决策内容无恙，纯格式损耗）——
    SKILL.md 增补"每轴单行 flow、禁止拆多行、写前照抄上一行形状"硬约束；
    复验轮格式失败归零、类型查全率 0.53 → 0.88（最弱模型，n=3，类别性判读）。
    注意分母口径：此为 On 臂首轮严格口径 → 复验轮自身对比；README 头条的 0 → 0.88
    是 Off 臂基线 vs On 复验轮对比，两处数字不等是分母不同而非矛盾。
    配套修复：scan_signals.py 中文关键词 `\b` 词边界失效（Python re Unicode
    下中文属 \w，永不命中）
- **Skill 自包含重构（消除跨 skill 引用）**：被多 skill 消费的方法 / 格式 / 规则
  全部下沉 `core/`——boundary / data-driven / permission / state-machine 四篇设计
  方法迁入 `core/methods/`，coverage（覆盖检查表）与 templates（升格更名
  case-format，用例格式硬约束）迁入 `core/`；test-case-review / api-testing 不再
  引用兄弟 skill 目录内的文件。新增 core 单一来源文档：schema-extraction.md
  （Schema 抽取规则，自 test-case-writing SKILL.md 抽出）、clarify-pattern.md
  （统一澄清 / 确认提问格式，替代三处各自为政的提问模板）、scripts/
  validate_schema.py（零依赖 Schema 校验器：YAML 转义 / TC 编号一致 / 占位符）
- **automated-e2e-testing 瘦身**：SKILL.md 473 → 188 行，Playwright 脚手架 / 配置 /
  场景代码模板 / Page Object 规范下沉新文件 references/playwright-conventions.md，
  SKILL.md 只保留工作流与决策点；Bug 条目字段表去重，统一引用
  core/report-template.md §3（唯一来源；严重度口径后经 S 系消歧升级，见下）
- **Bug 严重程度 S 系消歧（2026-08-23）**：Bug 严重程度从 P0/P1/P2 改为
  **S0/S1/S2**（bug-analysis 定级规则与 report-template §3 同步），与用例优先级
  P 系、风险等级 Critical 系词汇彻底分离；report-template 补 S 一词多义注
  （严重度 S 系 ≠ 类型矩阵「S 级语义信号」）
- **test-case-writing 弱模型行为修复群（2026-08-23 评测轮闭环）**：新增「逐模块
  推进与交付核对」硬约束（多模块输入只完成首模块 = 最严重交付缺陷）；阶段三增
  「维度核对」三条（主流程不可省 / 时间类规则双侧边界 / 状态机型负向底数——
  依据：评测轮两任务主流程用例丢 2/2、边界维度零增益的"维度坍缩"）；新增输出
  预算纪律（用例数封顶 min(可测点×1.5, 80)、附录仅代码模式产出、导读压缩——
  依据：实测 32K 截断事故与澄清仪式开销同源）；阶段四全检降级为轻量抽查
  （逐文档溯源 / coverage 19 维全检 / 多角色四视角全检废除，执行点迁至阶段三
  交付核对，coverage.md 自查表口径同步）；澄清"无需澄清"输出并入导读不单列
  章节；api-testing 参数矩阵明确为分析过程、不落盘中间文件
- **部署双形态适配（2026-08-23）**：evidence §6 声明「此时加载」在真实宿主
  （按需加载）与注入式形态（全部在场，靠阶段顺序防串扰）下的双重语义，qa 增
  注入式例外声明；boundary 降格为方法参考（强制边界纪律内联 test-case-writing
  阶段三维度核对——知识文件注入不改变弱模型行为，约束须在生成路径内联）；
  evidence / risk-model 的 status 示例 needs_verification → hypothesis 对齐枚举
- **description 全量瘦身**：10 个 skill 的 frontmatter description 统一为"正触发
  话术 + 一句产出 + 反触发指向"，机制细节（代码优先流程、Schema 抽取、增量更
  新等）移入正文新增的 When to Use 段（8 个 skill 补齐，与 qa / e2e 统一骨架）。
  常驻上下文合计 1929 → 1683 字符（-13%；前期"约 4300 字符"的读数为字节数口径
  的误判，实际中文 3 字节/字）；description 瘦身属触发行为变更，合入前需按迭
  代纪律跑触发评测确认不回退
- **架构红线新增三条**（validate_skills.py 同步实现并已负向自测）：① 禁止跨
  skill 引用（skill → 兄弟 skill 目录文件均违规，CI 拦截）；② description ≤300
  字符上限；③ 产品自包含——skills/ 内禁止引用 eval/ 等本地评测链路路径
  （公开收敛配套）。core 校验范围扩展到 core/**/*.md（含 methods/ 子目录）
- **eval 档案同步**：12 个 golden 任务的 skill_files_on 与 run_eval.py
  PIPELINE_STAGES 注入路径跟随迁移更新，内容外移的文件（schema-extraction /
  clarify-pattern / playwright-conventions / report-template）按"信息量等价"原则
  补入对应任务注入集；exploratory-testing 补无浏览器自动化时的降级路径说明
- **README 视觉重排**：顶部启用 banner 主视觉（hero.png，1600×800 压缩版，中心
  化排版），快速开始前置到首屏，实测效果表拆为"紧凑指标表 + 逐项口径清单"（长
  说明移出表格单元格），流水线 ASCII 图简化重排；中英双语同构
- **banner 整体重设计**：旧版（标题 + 标语 + 八流程块 + 三指标卡 + 元信息行）
  信息过载观感杂乱，重设计为极简 lockup——翡翠渐变 squircle 图标（放大镜 + 勾，
  QA 双关）+ "QA Skills" 词标（渐变强调）+ 标语一行 + 底部流程条一行；指标卡
  撤出图面（README 表格已有，不再重复）；social-preview / hero 双尺寸同源渲染
- **文档专业化（对齐主流开源项目规范）**：中英 README / CONTRIBUTING / DESIGN /
  examples / .github 社区文件 / eval 两级 README 全量风格统一（全角标点、中英文
  间距、口语化标题改客观表述、统一引号）；README 中英双语同构改写并新增"更多文档
  导航"；CONTRIBUTING 补开发环境与 PR 流程；修正 DESIGN.md 内指向仓库根文件的
  相对路径（./ → ../）与 harness README 两处 DESIGN 章节号过期引用。所有数字与
  口径声明逐字保留，未做任何语义变更（已做 token 级 diff 验证）
- **banner 口径勘误**：social-preview 图上"植入 bug 检出率 100% / 4-7 门通过"
  为旧同源裁判口径，改为与 README 一致的异构裁判口径（75% / 5-8，标注"异构
  裁判"），banner.html 同步并按既有流程 Playwright 重渲染
- **README 暗色模式与资产压缩**：hero 主视觉支持 prefers-color-scheme: dark
  自动切换（新增 hero-dark.png / banner-dark.html 同源暗色版）；hero.png 与
  social-preview.png 压缩重渲染（645KB→42KB、1.0MB→581KB，暂存产物实测值）
- **仓库布局重构**：11 个 skill 目录（10 skill + core）从仓库根迁入 `skills/`，
  产品本体与工程目录（eval/docs/examples/scripts/tests）一眼可分；安装后的
  宿主布局不变。install/uninstall、CI 校验、评测 harness、黄金集标注的路径
  已同步。**已用 `--link` 安装的用户 git pull 后需重跑 `install.sh`**（旧软链
  指向根目录已失效）；拷贝安装不受影响
- CI 拆为 validate + label 两个 job（PR 自动打领域标签）
- **README 实测数字换异构裁判口径**：可执行性改"规格符合度"并勘误旧称
  （Off 0.77→0.26 计 0 同口径）、检出 100%→75%（异构）、质量 Δ+6.1pp、API
  反向结果收窄 74% vs 52%；新增"口径边界"声明（预注入上界 + in-situ 探针 +
  成对胜率作废）
- **澄清反向结果修复闭环**：requirement-analysis 增补八类歧义强制扫描表
  （后经 2026-08-23 收敛迁至 core/clarify-pattern.md 单一权威源，两消费方改引用），
  test-case-writing 增 YAML 转义纪律；复验轮（clafix）澄清任务 On 检出 100%
  vs Off 85.2%，反向结果消除
- harness：X5 pass³ / X6 成对区分度守卫（平局率>80% 作废胜率）/ X7 judge 引文
  grounding 三个观察指标；G4 环境错误不入分母；skill 卡片 frontmatter 解析与
  YAML schema 校验；CI 依赖补 pyyaml；单测扩至 ~57 项（含冻结阈值防误改）
- EXPECTED.md：G4 勘误、异构复评结论（同源宽容偏差证实、G1a 转显著）、G7
  方向性通过、成对机制结论、v1.2 门提案、已知限制 #8/#9

### 新增

- **安装体验**：`install.sh` / `uninstall.sh`（自动检测宿主 skills 目录
  ~/.agents/skills 等，支持拷贝/软链两种方式与重装覆盖，安装时写入版本标识）；
  README 新增宿主兼容性矩阵与 markmap 渲染指引
- **DESIGN.md**：公开版设计文档（设计动机、三层架构、证据/风险模型、编排
  会话模型、可执行性失败模式、评测方法学、设计决策速查）
- **examples/**：同一 PRD 的 Skill On/Off 完整产出对照（取自验证轮真实产物）
- **README.en.md** 英文版，中英双语切换
- **assets/**：社交预览图及其 HTML 源（regenerate：改 banner.html 后 Playwright 截图）
- **Benchmark 手动工作流**（workflow_dispatch，本地维护、不入公开仓库）：CI 上
  跑黄金集质量门，产物上传 artifact；token 成本原因不随 push 触发
- **tests/**：harness 纯函数单测 20 项（统计/judge 校验/代码块解析/可执行性
  检查/确定性）——随 eval 本地维护，公开 CI 不跑
- Issue 模板升级为 YAML issue forms；PR 按路径自动打标（labeler）
- README "500 行红线"补 Red Hat ACE 实践出处链接
- **评测研究论文**（eval/reports/2026-08-21-benchmark-study，md/pdf/html 三格式，
  本地维护）：预注册基准评测与增益归因（§5 消融、§6 机制发现），配套单文件对照实验报告
- **评测新相位与新任务族**：routing（触发路由，35/35）与 pipeline（五阶段产物链
  交叉引用）两个观察型相位；golden 新增 req-clarify-ambiguity（澄清质量）与
  schema-extract-markmap（Schema 抽取，On-only）两任务；CONTAMINATION.md 污染
  检查机制设计；in-situ 探针 #1（n=1 无衰减）
- **AGENTS.md** 项目指令与 **docs/qa-skills-v2.md** v2 规划基线；DESIGN.md 归位
  docs/（与 v2 文档汇合）
- 运行归档补全：异构复评 / G7 泛化 / 强裁判成对 / 单文件消融 / s3 新任务族 /
  澄清复验共 8 个 run 目录登记入册（eval/results/，本地维护）

## [0.4.0] - 2026-08-20

全面审查修复（评测可信度 + skills 一致性 + harness 工程加固，41 文件）。

### 变更

- **评测数字对齐落盘数据**：成对评审实际 23 对/21 平（原引用中间态 20/18）；
  标注审计一致率均值 0.872（原宣称 0.90），12 个 annotation 逐任务写入真实值
- **预注册纪律补留痕**：EXPECTED.md 新增修订记录，如实披露 G2 阈值 0.75→0.85
  与验证轮同提交落地；立规门阈值修订必须独立提交先行
- **反向结果披露**：API 真实执行 On 52% < Off 87% 进入结论层与 v1.1 门提案
- harness：judge 增 GT-id 本地校验（幻觉 id 丢弃）与 GT 分母；G5 配对缺失判
  FAIL、G6 单主指标判定；mock 就绪探测 + 端口预检 + 执行异常包裹；可执行性
  指标无格式采样计 0 并新增无格式依赖的 content_violations
- skills：api-testing 修复 `requests.Session.base_url` 无效示例；markmap 模板
  附录 B 对齐 Critical/High/Medium/Low 新等级；Bug 条目字段/发现方式枚举/改动
  分类三处不一致归一
- golden：bug-import-offbyone 去除材料中泄露根因的注释；三处 annotation 计数
  纠正；P26 歧义与 strategy/rev 格式锚定可测点改写

## [0.3.0] - 2026-08-20

### 变更

- README 重写为开源项目首页风格（价值主张 + before/after 实例 + 实现逻辑）
- 文档全面对齐科学评估体系 v2 的命令、目录、工作流与验证状态

## [0.2.0] - 2026-08-20

Benchmark 重构为科学评估体系 v2。

### 新增

- 多样本生成（n=3）量化生成方差；任务层配对 bootstrap 95%CI
- 成对评审 + 位置互换；judge 3 采样多数表决
- E2E/API 真实执行环境（mock 被测应用 + chromium / mock 服务 + pytest）
- GT 标注独立审计与人工复核流程
- 预期效果门预注册冻结（EXPECTED.md v1.0）

### 变更

- 验证轮门判定 4/7 如实记录（含失败门诊断），不因数据改门
- 校准轮覆盖类数字被多样本复验证实为噪声膨胀（+28.8pp → +6.2pp）

## [0.1.0] - 2026-08-20

v2 改造：从两个 skill 升级为全生命周期 QA Agent Skills 框架。

### 新增

- 10 个 skill：qa 编排 + requirement-analysis / test-strategy / test-case-writing
  （references 6 篇方法）/ test-case-review / automated-e2e-testing / api-testing
  / exploratory-testing / bug-analysis / regression-testing
- core/ 共享知识库五件套：evidence / risk-model / executability /
  testing-principles / report-template
- 双轨产物：markmap（人执行）+ Test Case Schema（机器消费）
- 早期迭代：test-case-writing 代码驱动增强、两层审查架构、二阶交叉覆盖

[Unreleased]: https://github.com/fishzjp/qa-skills/compare/v0.10.0...HEAD
[0.10.0]: https://github.com/fishzjp/qa-skills/compare/v0.9.0...v0.10.0
[0.9.0]: https://github.com/fishzjp/qa-skills/compare/v0.8.1...v0.9.0
[0.8.1]: https://github.com/fishzjp/qa-skills/compare/v0.8.0...v0.8.1
[0.8.0]: https://github.com/fishzjp/qa-skills/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/fishzjp/qa-skills/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/fishzjp/qa-skills/compare/v0.5.1...v0.6.0
[0.5.1]: https://github.com/fishzjp/qa-skills/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/fishzjp/qa-skills/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/fishzjp/qa-skills/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/fishzjp/qa-skills/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/fishzjp/qa-skills/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/fishzjp/qa-skills/releases/tag/v0.1.0
