# Motor 自动典配与特性组合

## 这次解决什么

现在 motor-config-edit 有可执行的检索、转换和组合工具。基础模型负责理解目标、解析特性意图、检查现场条件和选择有歧义的候选；稳定的匹配、参数转换、冲突检查、文件生成和来源记录交给脚本执行。

自动查找顺序固定为 Motor → vLLM-Ascend。两仓都没有候选就提醒用户，不去 Hugging Face、ModelScope 或其他网站补一个猜测配置。用户已指定的原生配置不被自动替换，它可以独立进入特性组合。

```mermaid
flowchart TD
    A[模型、硬件、拓扑与特性意图] --> B{已有用户配置?}
    B -->|有| C[compose 原生配置副本]
    B -->|无| D[检索 Motor 典配]
    D -->|兼容候选| E[复制原生配置和 env]
    D -->|无兼容候选| F[检索 vLLM-Ascend 典配]
    F -->|明确可转换的候选| G[字面量参数转换为 Motor union 配置]
    F -->|没有或条件未确定| H[提示未找到或需检查，停止自动生成]
    C --> I[按需组合特性模块]
    E --> I
    G --> I
    I --> J[配置、差异、来源、setup 文件与未完成检查]
    J --> K[原生部署路径中的 setup、dry-run 与实机验证]
```

流程不会创建后台服务、MCP server、部署器或新业务配置格式。输出仍是原生 user_config.json/env.json；recipe-report.json 只是本次准备工作的回执，不作为 Motor 的运行配置。

## 三个可分开使用的操作

| 操作 | 输入和结果 |
| --- | --- |
| discover | 读取两个仓库，列出匹配、被排除的候选及理由，不生成配置 |
| prepare | 选择一个明确候选，复制或转换配置，可叠加特性，写入新目录 |
| compose | 读取用户已有原生配置，仅按明确请求组合/移除特性；无需 vLLM-Ascend 仓库 |

所有操作都通过同一个 scripts/recipes.py CLI。仓库可以位于本机，也可以由 Agent 通过已有 remote-dev 在目标端运行工具。根目录由用户、现有配置和现场查找得到，公共插件没有个人目录或 inventory。

检索器当前读取 Motor 的 model_configs/vllm/**/user_config.json 和对应 env.json，以及 vLLM-Ascend 的 docs/source/tutorials/models/*.md。它不维护模型白名单；发现新目录和文件会在下次调用中参与搜索。仓库布局无法识别或访问失败时返回 blocked，不把它当作“仓库里没有”。

模型身份匹配会归一大小写和分隔符，但不会把 V4 与 V4.1、Flash 与 Pro、W8A8 与 W4A4 当成同一个模型。Motor 目录名、实际 model 路径或 served name 可提供身份线索；还要查看候选中的真实量化、并行和上下文设置。来源和硬件匹配只代表候选可检查，不代表能够在目标资源上启动。

## 转换做到哪一步

自动转换识别教程中带具体模型身份和硬件条件的单条字面量 vllm serve 命令。参数按 references/engine-fields.json 中的类型转换，结构化参数保持 JSON 对象，明确记录源参数到 Motor engine_config 的字段映射。

输出复用当前 Motor 的 model_configs/vllm/pd_hybrid 原生 union 模板，并替换其中示例模型的引擎调优，避免把旧模型参数混进新模型。配套环境变量来自选中的教程；镜像、namespace、模型路径、挂载根和 served name 由本次目标提供。教程里的 host/port、可见卡号和下载来源开关不照搬，它们作为明确排除项记在回执中。

这个转换不声称将单服务配置变成经过验证的 P/D 典配。需要 P/D 的需求只能采用已建立的 P/D 配置；多角色脚本、Python launcher、变量展开、额外 setup 命令、未知参数或未知环境变量会停止自动转换并要求检查，不执行教程 shell，也不悄悄丢参数。

多个候选时返回 needs_selection。Agent 应结合版本、量化、上下文和拓扑选择明确 ID，不能随便取第一个。有相关文档但没有精确可转换命令时返回 needs_review；真正查无候选才是 not_found。

## 特性如何组合和拆卸

每项特性在 references/features/ 中有独立 JSON 模块，维护 id/别名、handler、来源、依赖、冲突、硬件选择和运行检查。当前提供：

- mmc：vLLM 原生 P/D 配置上的 MemCache 池化组合。
- prefix-cache：独立的前缀缓存开关，处理正负及下划线别名冲突。

自然语言“带 MMC 池化”会映射到 mmc，并在检索前要求 P/D 候选。简单开关可通过 engine_flag 映射扩展；结构性特性通过专用的小 handler 处理。未知特性停止并给出缺口，不猜字段。新增映射需要读当前原生实现并补兼容和组合验证。

移走一个模块后，后续调用不能再选择它；这不会撤销正在运行的服务。需要生成不带某项特性的配置时，在映射仍存在的情况下使用 --disable-feature。enable/disable 始终写新副本，运行中服务是否更新由 deploy 的已有授权和原生机制决定。

### MMC 的组合语义

MMC 保留 P/D 原来的 MooncakeConnectorV1/V2 或 MooncakeHybridConnector，包括角色、端口和自定义参数；通过 MultiConnector 加入一个同角色的 AscendStoreConnector，并与全局 kv_cache_store_config.backend=memcache 对齐。重复添加不会插入重复 connector。已有其他存储后端、错误角色或不认识的 connector 链会被阻塞。

A2/A5 的 LocalService 使用 inprocess；A3 支持 inprocess 或明确选择的 standalone。硬件模式和候选协议集中在 mmc.json；仍要核实目标后端版本与实际组网。DRAM 容量必须根据目标内存和进程/worker 数规划，不能从模型名猜一个生产配额。

提供 dram_size/protocol 后，会在输出的 mmc/ 下生成两份原生 conf，并记录它们在原生 deployer 中的目标位置。未提供则保留配置候选，并明确列出 feature setup 未完成。默认不设置 SSD 或操作块设备。

**原生 Motor 不会自动读取这里新生成的 mmc/ 目录。** deploy 已接入 setup 交接要求：Agent 必须将文件纳入任务独占的原生 deployer 输入，或核实当前版本支持的其他原生配置路径和分发方式，再运行 dry-run/部署。不能为方便而覆盖共享模板。找不到隔离且受支持的接入方式就报告 BLOCKED。

运行验收还需检查 MetaService/LocalService、实际 DRAM/协议和有足够上下文的缓存复用证据。配置里写了 backend、Pod Ready 或服务能返回一次推理，都不能代替池化命中验收。

## 调用示例

在新对话里使用插件入口，不需要先切到代码仓：

```text
$mindie-agent:motor-config-edit 给 GLM-5.3-Flash 的 A2 部署找典配，加 MMC 池化，先生成配置和待确认项，不部署。

$mindie-agent:motor-config-edit 给 Qwen3-32B-W8A8 的 A2 部署找典配，Motor 没有就查 vLLM-Ascend，并说明转换结果。

$mindie-agent:motor-config-edit 基于我已有的配置副本移除 MMC，保留原模型、namespace、镜像和其他特性，先不修改运行服务。
```

工具命令、参数和来源状态的完整说明在技能的 [recipe-workflow](../plugins/mindie-agent/skills/motor-config-edit/references/recipe-workflow.md) 和 [feature-modules](../plugins/mindie-agent/skills/motor-config-edit/references/feature-modules.md)。

## 本轮真实验证

通过本地已安装插件中的脚本，实际读取两个现有 Git 仓库，没有用伪造仓库替代以下路径验收：

- Motor revision：4f454cfca2e20ed91efb998f8af2ed7b08e8ad3f。
- vLLM-Ascend revision：cf81dfd2835aa865df7797474e7e7b6b799cf8f7。

| 模型/输入 | 硬件 | 结果 |
| --- | --- | --- |
| GLM-5.3-Flash + MMC | A2 | Motor 典配命中，生成原生配置与两份 MMC conf |
| DeepSeek-V4-Flash + MMC | A3 | Motor 典配命中，保留 HybridConnector 并叠加池化 |
| Qwen3-32B-W8A8 | A2 | Motor 无该典配，从 vLLM-Ascend 转换；TP4、JSON 编译配置与量化参数保留 |
| Qwen3-32B-W4A4 | A3 | 从 vLLM-Ascend 转换；TP2 与该变体的参数保留 |
| Motor-No-Such-Model-991（故意构造的负例） | A2 | not_found，退出码 2，不创建配置目录，不触发第三方查找 |

输入中的镜像、路径和 namespace 是明确标记的配置测试值，没有据此操作真实模型服务。测试检查了产物及来源回执，不声称这些值在实机可用。

仓库完整测试 44 passed、2 skipped，其中包含真实两仓路径用例，以及已有配置独立 compose、MMC 幂等/移除/冲突、保留传输链、无效容量/模式、正负参数冲突、拒绝未建模 shell、输出保护和来源不可用等检查。单元测试使用隔离数据，不能代替真实仓库路径用例；两者分别执行。

另外通过已安装 compose 对真实 DeepSeek-V4-Flash A3 原生配置执行启用再移除 MMC，确认最终配置和 env 恢复原始语义，原文件未改。中文特性别名也有单独回归，未知中文意图不会落到无关开关。

本地插件继续使用 mindie-agent@mindie-agent 0.1.40。14 个 Motor 入口可发现，47 个 Motor 技能文件与缓存逐项一致。冻结 hooks、共享运行时、Motor 和 vLLM-Ascend 源码均未修改；没有上游 PR、公共知识上传或历史记录导入。

本轮没有执行原生 dry-run、模型部署/推理、MMC 实际入池/命中，也没有创建新模型对话验证自动路由。所有生成回执保持 runtime_verified=false。当前 PATH CLI 仍是此前检查的旧版本；本轮安装/脚本测试不等于完整 host-hook 兼容验收。
