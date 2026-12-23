from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
root=Path(__file__).resolve().parents[1]/'2026-12-21'
refs=root.parents[1]/'references'
font=ImageFont.truetype('/System/Library/Fonts/Hiragino Sans GB.ttc',18)
for ref,slug in [('dashboard','dashboard'),('market-analysis','market-demo'),('strategy-lab','strategy-demo')]:
 board=Image.new('RGB',(1800,2040),'#080f19'); d=ImageDraw.Draw(board)
 for i,(size,theme) in enumerate([('1920x1080','dark'),('1920x1080','light'),('1440x900','dark'),('1440x900','light')]):
  for x,path,title in [(12,refs/(ref+'.png'),'正式原型'),(906,root/f'prototype-v1-{slug}-{theme}-{size}.png',f'Chrome {size} {theme}')]:
   im=Image.open(path).convert('RGB'); im.thumbnail((880,465)); d.text((x,12+i*505),title,font=font,fill='white'); board.paste(im,(x,42+i*505))
 board.save(root/f'comparison-{ref}.png')
