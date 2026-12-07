# 一键推送到 GitHub
# 用法：先在 GitHub 上新建一个空仓库，然后把地址粘到下面的 $REMOTE 里

$REMOTE = "https://github.com/你的用户名/lab-agent.git"

Set-Location "$env:USERPROFILE\Desktop\lab-agent"

# 如果之前配过远程，先删掉
git remote remove origin 2>$null

git remote add origin $REMOTE

# 首次推送（会弹出窗口让你登录 GitHub）
git push -u origin main

if ($LASTEXITCODE -eq 0) {
    Write-Host ""
    Write-Host "✅ 推送成功！仓库地址：" -ForegroundColor Green
    Write-Host "   $($REMOTE -replace '\.git$','')" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "把这个地址填到百度的「作品链接」里。" -ForegroundColor Yellow
} else {
    Write-Host ""
    Write-Host "❌ 推送失败，常见原因：" -ForegroundColor Red
    Write-Host "   1. 仓库地址填错了（要 https 开头，以 .git 结尾）"
    Write-Host "   2. 建仓库时勾了 Add README，导致远程已有提交 → 改用：git push -u origin main --force"
    Write-Host "   3. 没登录 → 会弹窗，输入 GitHub 账号密码即可"
}
