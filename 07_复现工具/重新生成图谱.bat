@echo off
chcp 65001 >nul
cd /d "%~dp0"
python build_knowledge_graph_dark.py --output "..\05_图谱与量化成果\知识图谱.html"
if errorlevel 1 (
  echo 生成失败，请检查 Python 是否安装。
) else (
  echo 图谱已重新生成。
)
pause
