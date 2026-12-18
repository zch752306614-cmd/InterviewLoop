# InterviewLoop Frontend

Vue 3 + TypeScript + Vite 前端工程（官方 `create-vue` 脚手架生成）。

## 环境要求

| 项 | 要求 | 依据 |
| --- | --- | --- |
| Node | **^22.18.0 \|\| >=24.12.0** | `package.json` 的 `engines`；Vite 8 另要求 `^20.19.0 \|\| >=22.12.0` |
| npm | 10+ | Node 22 自带 |

仓库根 [`.nvmrc`](../.nvmrc) 固定为 `22.20.0`。使用 nvm-windows 时先切换版本：

```powershell
nvm use 22.20.0
node -v   # v22.20.0
npm -v    # 10.x
```

`frontend/.npmrc` 设置了 `engine-strict=true`，Node 版本不符时 `npm install` 会直接报 `EBADENGINE`，而不是等到 `npm run dev` 才抛出 `SyntaxError: Unexpected token '.'`。

> PowerShell 若提示「禁止运行脚本 npm.ps1」，改用 `npm.cmd run dev`，或执行 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`。

## 本地运行

```bash
npm install
npm run dev
```

访问 <http://127.0.0.1:5173>，首页展示后端 `/api/v1/health` 连通状态。

## 环境变量

| 文件 | 用途 |
| --- | --- |
| `.env.example` | 配置样例，**提交到 Git** |
| `.env.development` | 开发环境变量（无敏感信息，可提交） |
| `.env.local` / `.env.*.local` | 本地覆盖，**已被忽略** |

> `VITE_` 前缀的变量会打进浏览器产物，**禁止放任何密钥**。API Key 只能留在后端 `.env`。

`vite.config.ts` 通过 `loadEnv` 读取 `VITE_API_PROXY_TARGET`，把 `/api` 代理到本机 FastAPI；后端同时配置了 CORS 白名单，便于后续独立部署。

## 校验

```bash
npm run type-check   # vue-tsc 类型检查
npm run lint         # oxlint + eslint
npm run format       # prettier 格式化 src/
npm run build        # 类型检查 + 生产构建
```

## 目录

| 路径 | 职责 |
| --- | --- |
| `src/api/` | Axios 实例与接口定义（类比 Java 的 Feign Client / Service 层） |
| `src/router/` | 路由表 |
| `src/stores/` | Pinia 状态（后续模块填充） |
| `src/views/` | 页面 |
| `src/assets/` | 全局样式 |
