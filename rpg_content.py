"""Versioned cosmetics/achievement definitions. IDs are permanent."""
ITEMS={}
def item(id,name,slot,world,rarity,price=0,currency='FC',unlock='',color=''):
    ITEMS[id]=dict(id=id,name=name,slot=slot,world=world,rarity=rarity,price=price,currency=currency,unlock=unlock,color=color)
# Starter layers are built in; 15 matched set pieces + 25 other items.
for prefix,world,names,palette in [
 ('forest','overworld',['Изумрудный венец','Доспех лесного стража','Изумрудный клинок','Плащ листьев','Светлячки'],['#80ad54','#558445','#86d4ad','#507f3d','#d5eaa1']),
 ('inferno','nether',['Адская корона','Базальтовая броня','Пламенный клинок','Плащ углей','Огненная аура'],['#e3ac60','#6e414b','#f78d44','#bd5042','#ffad68']),
 ('void','end',['Венец пустоты','Кристальная броня','Посох Энда','Плащ пустоты','Аметистовое сияние'],['#c2a0ef','#7360a8','#d4c2fb','#8163bb','#bc8be8'])]:
    for i,(slot,n,color) in enumerate(zip(['head','body','hand','back','aura'],names,palette)):
        item(prefix+'-'+slot,n,slot,world,['rare','epic','uncommon','rare','rare'][i],[180,350,80,240,200][i],color=color)
for v in [
 ('cap','Шапка путника','head','overworld','common',25,'FC','','#c8a479'),('scarf','Шарф странника','back','overworld','common',40,'FC','','#ca9b69'),('tunic','Доспех покорителя миров','body','overworld','mythic',0,'','marathon','#e5b878'),('lantern','Фонарь рассказчика','hand','overworld','rare',0,'','path:series:20','#f0c46c'),('fox','Лисёнок-хранитель','pet','overworld','rare',300,'FC','','#dd924c'),('cat','Кот летописца','pet','end','rare',0,'','path:anime:20','#9f88c1'),('slime','Лавовый слизень','pet','nether','rare',0,'','path:games:20','#f09248'),('forest-bg','Летопись прошлого','background','overworld','rare',0,'','legacy:anime','#82af64'),('nether-bg','Хранитель времени','background','nether','rare',0,'','legacy:games','#b65741'),('end-bg','Острова Энда','background','end','uncommon',120,'FC','','#8a6bb8'),('gold-frame','Золотая рамка легенды','frame','overworld','legendary',0,'','level:50','#ddb867'),('crystal-frame','Печать владыки миров','frame','end','mythic',0,'','level:100','#c19be5'),('end-wings','Крылья Энда','back','end','legendary',800,'FC','','#a389d8'),('star-aura','Звёздная корона','aura','end','legendary',0,'','level:75','#e0c3ff'),('compass','Компас странника','hand','overworld','rare',12,'QM','','#d5bb78'),('quest-cape','Плащ искателя','back','nether','epic',20,'QM','','#dc8966'),('quest-frame','Знак приключений','frame','end','rare',8,'QM','','#e3b976'),('level5','Бандана новичка','head','overworld','uncommon',0,'','level:5','#83b95b'),('level10','Рамка путешественника','frame','overworld','rare',0,'','level:10','#a7d57a'),('level20','Серебряный нагрудник','body','overworld','rare',0,'','level:20','#a6c1ce'),('level30','Шлем повелителя пустоты','head','end','epic',0,'','level:30','#b8a0ec'),('perfect-blade','Клинок перфекциониста','hand','nether','legendary',0,'','g-perfect-10','#f0d07a'),('chronicle','Книга тысячи историй','hand','end','mythic',0,'','a-completed-1000','#e99dcf'),('legacy-frame','Рамка первооткрывателя','frame','overworld','rare',0,'','legacy','#dcbf80'),('three-wings','Крылья трёх миров','back','end','mythic',0,'','all-path-50','#ed9edd')]:item(*v)
assert len(ITEMS)==40
AWARDS=[]
def ladder(prefix,cat,kind,thresholds,names,branch,secret_last=False):
    parent=''
    for i,(n,title) in enumerate(zip(thresholds,names)):
        id=f'{prefix}-{n}';AWARDS.append(dict(id=id,cat=cat,metric=cat+':'+kind,target=n,name=title,branch=branch,rarity=['common','uncommon','rare','epic','legendary','mythic'][min(5,i)],parent=parent,hidden=secret_last and i==len(thresholds)-1));parent=id
ladder('g-trophy','games','steam_achievement',[1,10,50,100,500,1000,2500],['Первый трофей','Охотник','Стальной путь','Сто побед','Охотник за трофеями','Тысяча трофеев','Сокровищница'],'Трофеи',True)
ladder('g-perfect','games','perfect',[1,3,5,10,25,50],['Безупречный','Триумф','Мастерство','Перфекционист','Непревзойдённый','Абсолютная легенда'],'Идеальные игры',True)
ladder('g-story','games','story',[1,5,10,25,50],['Первая легенда','В путь','Искатель историй','Ветеран приключений','Хранитель саг'],'Сюжет')
ladder('a-completed','anime','completed',[1,10,25,50,100,250,500,1000],['Первая глава','Цветение','Летописец','Знаток историй','За гранью экрана','Древняя летопись','Великий хронист','Тысяча историй'],'Хроники',True)
ladder('a-episode','anime','episode',[1,12,50,100,250,500,1000,2500,5000,10000],['Начало просмотра','Первый цикл','Пятьдесят глав','Сотня глав','Свитки','Большая летопись','Тысяча эпизодов','Храм историй','Архив веков','Бесконечная история'],'Эпизоды',True)
ladder('s-completed','series','completed',[1,3,5,10,25,50],['Финальные титры','Три истории','Знаток экрана','Последний эпизод','Хранитель финалов','Корона рассказчика'],'Истории',True)
ladder('s-season','series','season',[1,5,10,25],['Первый сезон','Новый сезон','Десять сезонов','Сага продолжается'],'Сезоны')
ladder('s-episode','series','episode',[1,25,100,500],['Первая серия','Вечер историй','Сто эпизодов','Мастер экрана'],'Эпизоды')
ladder('all-level','all','level',[5,10,20,30,50,100],['Искатель','Путешественник','Ветеран','Мастер','Легенда','Владыка миров'],'Уровень',True)
ladder('all-path','all','path',[5,10,20,50],['Три дороги','Три мира','Хранитель миров','Владыка трёх миров'],'Три мира',True)
assert len(AWARDS)==60
QUESTS={'trophies':('steam_achievement',3,1,'Охотник за трофеями'),'anime':('anime:episode',12,2,'Хроники нового мира'),'season':('season',1,2,'Великая история'),'perfect':('perfect',1,5,'Абсолютное мастерство')}

QUESTS.update({'trophies10':('steam_achievement',10,3,'Сокровищница трофеев'),'anime24':('anime:episode',24,3,'Два новых свитка'),'series8':('series:episode',8,2,'Марафон историй'),'stories':('story',1,2,'Финал приключения')})
