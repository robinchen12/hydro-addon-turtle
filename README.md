# Turtle 绘图判题

> turtle 0.3.0 · HydroOJ 插件

Turtle 绘图判题：Python turtle 绘图题自动判分。伪 turtle 拦截 API 生成图元 JSON，再按几何特征与标准答案比对，可区分正确/错误图形并给出差异提示。配套 `py.py3turtle` 语言入口。

## 演示视频

> [观看中文配音介绍视频](https://github.com/robinchen12/hydro-addon-turtle/releases/tag/video)（1280×720，约 1 分钟）

## 功能

- Python turtle 绘图题自动判分
- 伪 turtle 拦截 API 生成图元 JSON，再按几何特征与标准答案比对，可区分正确/错误图形并给出差异提示
- 配套 `py.py3turtle` 语言入口

## 路由

见 `index.ts` 中注册的 Handler

## 安装

```bash
# 1. 放进 Hydro 的 addons 目录
git clone https://github.com/robinchen12/hydro-addon-turtle.git /root/.hydro/addons/turtle

# 2. 登记到 /root/.hydro/addon.json 的 addons 数组
#    形如 "/root/.hydro/addons/turtle"

# 3. 重启
pm2 restart hydrooj
```

## 配置

安装后在「控制面板 → 系统设置」中搜索 `turtle` 对应的配置项。部分插件需要先安装同站点的其他插件（如宠物/课程依赖硬币系统），请按「功能」一节说明准备。

## 兼容

- HydroOJ 5.x Community
- Node.js 18+

## License

MIT，详见 [LICENSE](./LICENSE)
