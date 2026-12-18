# InterviewLoop Frontend

Vue 3 + TypeScript + Vite 前端工程（官方 `create-vue` 脚手架生成）。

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
