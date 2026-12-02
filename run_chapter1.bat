@echo off
chcp 65001 >nul
cd /d "%~dp0"
python run_pipeline.py ^
  --pdf "ebook\古今数学思想  （第一册）.pdf" ^
  --project "projects\古今数学思想_第一册" ^
  --start-page 6 --end-page 20 --printed-start 1 ^
  --toc-pages 1-4 ^
  --chapter "第一章 美索不达米亚的数学" ^
  --book-title "古今数学思想 第一册" ^
  --voice zh-CN-YunxiNeural
pause
