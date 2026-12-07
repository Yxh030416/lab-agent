# 上传到 GitHub：3 步

> 我没法直接推送到你的 GitHub，因为这台电脑上没有登录过你的账号（没装 gh CLI、没有 SSH key、没保存 token）。
> 但除了"点按钮"和"输密码"，其他都做完了。下面 3 步总共 3 分钟。

---

## 第 1 步：在 GitHub 建一个空仓库（1 分钟）

1. 打开 <https://github.com/new>
2. **Repository name** 填：`lab-agent`
3. **Public**（一定要选公开，否则 HR 打不开）
4. ⚠️ **下面三个勾都不要勾**（Add README / Add .gitignore / Choose a license）
   - 勾了会导致推送冲突
5. 点 `Create repository`

建好后页面会显示一段命令，你只需要复制里面这个地址：

```
https://github.com/你的用户名/lab-agent.git
```

---

## 第 2 步：粘贴地址并运行（1 分钟）

1. 用记事本打开本文件夹里的 **`推送到GitHub.ps1`**
2. 把第一行的地址换成你刚才复制的：

```powershell
$REMOTE = "https://github.com/你的用户名/lab-agent.git"
```

3. 右键这个文件 → **使用 PowerShell 运行**

> 如果提示"禁止运行脚本"，先在这个 PowerShell 窗口执行一次：
> ```powershell
> Set-ExecutionPolicy -Scope Process Bypass
> ```

---

## 第 3 步：登录并确认

第一次推送会弹出一个窗口让你登录 GitHub，登录后会自动完成。

看到 ✅ 就成功了。打开 `https://github.com/你的用户名/lab-agent` 应该能看到 README。

---

## 出问题怎么办

| 报错 | 原因 | 解决 |
|---|---|---|
| `remote origin already exists` | 之前配过 | 脚本已自动处理 |
| `rejected ... fetch first` | 建仓库时勾了 README | `git push -u origin main --force` |
| `Authentication failed` | 没登录/密码错 | GitHub 现在要用 **Personal Access Token** 当密码，见下方 |
| `Set-ExecutionPolicy` 报错 | 脚本执行策略 | 用上面的命令临时放开 |

### 关于密码：GitHub 已经不支持账号密码了

如果弹窗输密码提示失败，用 **Token** 代替：

1. 打开 <https://github.com/settings/tokens>
2. `Generate new token` → `classic`
3. 勾选 **`repo`** 权限
4. 生成后复制那串 `ghp_xxx`
5. 密码栏里粘贴 token

---

## 推完之后

仓库地址填到百度的「作品链接」：

```
https://github.com/你的用户名/lab-agent
```

**强烈建议再补一步**：把项目跑起来截 4 张图放进 `screenshots/` 文件夹（登录页、实验室列表、AI 对话、审核页），然后：

```powershell
git add screenshots/
git commit -m "docs: 补充项目截图"
git push
```

**有截图的仓库和没截图的仓库，招聘方点开后的感受完全不同。**
