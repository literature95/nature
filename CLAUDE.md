# CLAUDE.md

本文件为 Claude Code (claude.ai/code) 在此代码仓库中工作时提供指导。

## 项目概述

Nature-AI 是一个 AI 驱动的小说创作平台，将创作过程结构化为 10 步工程化工作流程。平台使用单代理多角色架构来模拟专业创作团队的协作，确保整个小说创作过程中的一致性和可追溯性。

## 实际项目结构

### 前端 (Next.js 创作工作台)
```
nature-ai/frontend/
├── app/
│   ├── page.tsx                     # 首页：项目列表
│   ├── project/
│   │   ├── [id]/
│   │   │   ├── page.tsx             # 项目概览（10步进度总览）
│   │   │   ├── step/
│   │   │   │   ├── 1-genre/page.tsx       # 题材选择
│   │   │   │   ├── 2-synopsis/page.tsx    # 内容简介
│   │   │   │   ├── 3-background/page.tsx  # 背景设定
│   │   │   │   ├── 4-main-plot/page.tsx   # 主线情节
│   │   │   │   ├── 5-sub-plots/page.tsx   # 支线情节
│   │   │   │   ├── 6-characters/page.tsx  # 人物设定
│   │   │   │   ├── 7-auxiliary/page.tsx   # 辅助设定
│   │   │   │   ├── 8-outline/page.tsx     # 章节大纲
│   │   │   │   ├── 9-write/page.tsx       # 逐章创作
│   │   │   │   └── 10-review/page.tsx     # 审查修订
│   │   │   └── read/page.tsx              # 纯阅读模式
│   │   └── layout.tsx
│   ├── components/
│   │   ├── step1/
│   │   │   └── GenreSelector.tsx
│   │   ├── step2/
│   │   │   └── SynopsisEditor.tsx
│   │   ├── step3/
│   │   │   ├── WorldEditor.tsx
│   │   │   ├── GeographyPanel.tsx
│   │   │   ├── FactionPanel.tsx
│   │   │   └── PowerSystemPanel.tsx
│   │   ├── step4/
│   │   │   └── MainPlotEditor.tsx       # 四阶段可视化编辑
│   │   ├── step5/
│   │   │   └── SubPlotManager.tsx
│   │   ├── step6/
│   │   │   ├── CharacterCard.tsx
│   │   │   └── CharacterForm.tsx
│   │   ├── step7/
│   │   │   ├── SkillEditor.tsx
│   │   │   ├── ItemEditor.tsx
│   │   │   └── LocationEditor.tsx
│   │   ├── step8/
│   │   │   ├── OutlineTree.tsx          # 大纲树形结构
│   │   │   └── ChapterOutlineCard.tsx
│   │   ├── step9/
│   │   │   ├── ChapterWriter.tsx        # 核心：流式写作界面
│   │   │   ├── StreamingContent.tsx     # 流式内容渲染
│   │   │   └── WritingToolbar.tsx       # 续写/改写/换版
│   │   ├── step10/
│   │   │   ├── ReviewReport.tsx
│   │   │   └── IssueCard.tsx
│   │   └── shared/
│   │       ├── StepProgress.tsx         # 10步进度条
│   │       ├── ConfirmDialog.tsx
│   │       ├── LoadingAgent.tsx         # Agent 工作中动画
│   │       └── ExportDialog.tsx
│   ├── lib/
│   │   ├── api.ts
│   │   ├── sse.ts
│   │   └── stores/
│   │       └── project.ts              # Zustand 全局状态
│   └── styles/
│       └── globals.css
```

### 后端 (FastAPI)
```
nature-ai/backend/
├── main.py
├── api/
│   ├── routes/
│   │   ├── project.py              # 项目 CRUD
│   │   ├── step.py                 # 统一步骤端点
│   │   │   # POST /project/{id}/step/1   → 生成题材
│   │   │   # PUT  /project/{id}/step/1   → 用户编辑确认
│   │   │   # POST /project/{id}/step/2   → 生成简介
│   │   │   # ...
│   │   │   # POST /project/{id}/step/9/chapter/{n}  → 生成第N章
│   │   │   # POST /project/{id}/step/10  → 执行审查
│   │   │   └── export.py               # 导出
│   └── deps.py
├── agent/
│   ├── novel_agent.py              # Single Agent 核心
│   ├── context_slicer.py           # 上下文切片器 ★关键
│   └── prompts/
│       ├── step1_genre.py
│       ├── step2_synopsis.py
│       ├── step3_background.py
│       ├── step4_main_plot.py
│       ├── step5_sub_plots.py
│       ├── step6_characters.py
│       ├── step7_auxiliary.py
│       ├── step8_outline.py
│       ├── step9_chapter.py        # 最复杂的 Prompt
│       └── step10_review.py
├── core/
│   ├── project_store.py            # 项目数据存取
│   ├── consistency_checker.py      # 一致性检查引擎
│   └── export_service.py           # TXT/EPUB 导出
├── models/
│   ├── db.py
│   ├── schemas.py                  # 每个步骤的 Pydantic Schema
│   └── orm.py
├── services/
│   └── llm.py                      # MiMo API 调用封装
└── config.py
```

### 数据存储
```
nature-ai/data/
└── projects/                        # 项目数据目录
    └── {project_id}/
        ├── project.json             # 完整项目数据
        └── chapters/                # 章节文件
            ├── ch001.json
            ├── ch002.json
            └── ...
```

## 架构设计

### 1. 单代理六角色模型
- **novel_agent.py**：统一的 Agent 核心，通过 prompts/ 中的不同 prompt 文件切换角色
- **上下文切片器**：关键组件，负责管理长篇小说的上下文窗口限制

### 2. 10步创作流程（与路由对应）
1. **step1-genre**: 题材选择（GenreSelector）
2. **step2-synopsis**: 内容简介（SynopsisEditor）
3. **step3-background**: 背景设定（WorldEditor + GeographyPanel/FactionPanel/PowerSystemPanel）
4. **step4-main-plot**: 主线情节（MainPlotEditor）- 四阶段可视化
5. **step5-sub-plots**: 支线情节（SubPlotManager）
6. **step6-characters**: 人物设定（CharacterCard + CharacterForm）
7. **step7-auxiliary**: 辅助设定（SkillEditor/ItemEditor/LocationEditor）
8. **step8-outline**: 章节大纲（OutlineTree + ChapterOutlineCard）
9. **step9-write**: 逐章创作（ChapterWriter + StreamingContent + WritingToolbar）
10. **step10-review**: 审查修订（ReviewReport + IssueCard）

### 3. API 设计模式
- **step.py**：统一步骤端点，支持 POST（生成）和 PUT（确认）
- **step9 特殊处理**：支持 `/step/9/chapter/{n}` 直接生成指定章节

## 关键组件说明

### 前端核心组件

#### ChapterWriter (step9)
- **功能**：流式写作界面的核心组件
- **依赖**：
  - StreamingContent.tsx：渲染流式输出
  - WritingToolbar.tsx：提供续写、改写、换版功能
  - sse.ts：处理 SSE 连接

#### 上下文切片器 (关键)
- **位置**：backend/agent/context_slicer.py
- **作用**：从 data/projects/{project_id}/ 读取已确认数据
- **策略**：
  - 当前章节大纲（完整）
  - 前一章内容（完整）
  - 前 3 章摘要（200字符）
  - 相关角色/设定（向量检索）
  - 活跃伏笔列表

#### 数据存储
- **格式**：JSON 文件存储在 data/projects/ 目录
- **结构**：每个项目一个目录，包含 project.json 和 chapters/ 子目录
- **优点**：版本友好，易于调试，支持大文件

## 开发工作流

### 环境设置
```bash
# 项目根目录
cd nature-ai

# 启动所有服务
docker compose up -d

# 后端（FastAPI）
cd backend
uvicorn main:app --reload --port 8000

# 前端（Next.js）
cd frontend
npm run dev
```

### 开发命令
```bash
# 后端
cd backend
uvicorn main:app --reload --port 8000

# 前端
cd frontend
npm run dev

# 数据管理
# 新项目：data/projects/{new-id}/
# 章节文件：data/projects/{id}/chapters/ch001.json
```

## 编码规范

### 前端规范
- 使用函数组件和 TypeScript
- 每个步骤组件放在对应的 step/ 目录下
- 共享组件放在 components/shared/
- 使用 Zustand 进行状态管理（stores/project.ts）

### 后端规范
- FastAPI 路由按功能分组
- 每个 step 的 prompt 对应一个文件
- Agent 逻辑集中在 novel_agent.py
- 数据访问通过 project_store.py

### API 端点规范
```
# 项目管理
GET    /projects              # 获取项目列表
POST   /projects              # 创建新项目
GET    /projects/{id}         # 获取项目详情
PUT    /projects/{id}         # 更新项目

# 步骤操作
POST   /projects/{id}/step/{n}    # 生成第n步内容
PUT    /projects/{id}/step/{n}    # 确认第n步内容

# 章节操作（仅第9步）
POST   /projects/{id}/step/9/chapter/{n}  # 生成第n章

# 导出
POST   /projects/{id}/export  # 导出为 TXT/EPUB
```

## 关键设计决策

### 1. 文件存储 vs 数据库
- **选择**：JSON 文件存储
- **原因**：简单、直观、易于版本控制、适合文本内容

### 2. 统一步骤端点
- **设计**：单个 step.py 处理所有 10 个步骤
- **优势**：路由简洁，易于维护，统一的确认/拒绝逻辑

### 3. 流式写作界面
- **实现**：SSE + StreamingContent 组件
- **特性**：实时显示创作过程，支持续写、改写、换版

### 4. 上下文管理
- **策略**：动态切片 + 缓存
- **优化**：避免上下文溢出，确保创作连贯性

## 扩展指南

### 添加新步骤
1. 在 frontend/app/project/[id]/step/ 创建新目录
2. 在 frontend/components/ 下创建对应的组件目录
3. 在 backend/agent/prompts/ 添加新的 prompt 文件
4. 更新 step.py 中的路由处理

### 自定义导出格式
1. 在 backend/core/export_service.py 添加新导出器
2. 在 frontend/components/shared/ExportDialog.tsx 添加选项

### 添加新的 Agent 角色
1. 在 novel_agent.py 中添加角色切换逻辑
2. 为每个角色创建独立的 prompt 文件

## 调试技巧

### 查看项目数据
```bash
# 直接查看 JSON 文件
cat data/projects/{project-id}/project.json

# 查看特定章节
cat data/projects/{project-id}/chapters/ch001.json
```

### 测试 SSE 流式传输
```bash
# 使用 curl 测试章节生成
curl -N POST http://localhost:8000/api/projects/{id}/step/9/chapter/1 \
  -H "Content-Type: application/json" \
  -d '{"outline": "第一章大纲"}'
```

### 日志查看
```bash
# 查看后端日志
docker compose logs backend

# 查看前端日志（浏览器控制台）
# 或 npm run dev 中的终端输出
```

## 常见问题

### 1. 上下文溢出
- **现象**：LLM 返回内容不完整
- **解决**：调整 context_slicer.py 中的切片参数

### 2. SSE 连接中断
- **现象**：流式传输突然停止
- **解决**：检查网络连接，添加重连逻辑

### 3. 数据不一致
- **现象**：章节内容与设定冲突
- **解决**：运行一致性检查器，或手动修复 JSON 文件

### 4. 导出格式问题
- **现象**：导出的排版不正确
- **解决**：检查 export_service.py 中的模板