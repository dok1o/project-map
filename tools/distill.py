import json,sys,time,urllib.request
from pathlib import Path
d=Path(sys.argv[1]); words=(d/"vocab.txt").read_text("utf8").split(); out=d/"pairs.jsonl"
done={json.loads(l)["w"] for l in out.read_text("utf8").splitlines()} if out.exists() else set()
todo=[w for w in words if w not in done]; B=20; t=time.time()
def gen(p):
    b=json.dumps(dict(model="qwen2.5:7b",prompt=p,stream=False,options=dict(temperature=0,num_predict=700,num_ctx=2048))).encode()
    return json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/api/generate",b,{"Content-Type":"application/json"}),timeout=300))["response"]
with out.open("a",encoding="utf8") as f:
    for i in range(0,len(todo),B):
        ws=todo[i:i+B]
        p=("Переведи английские слова из программ и офисных документов на русский. Для каждого слова дай от 1 до 4 русских слов, которыми человек назвал бы это при поиске: перевод и синонимы. "
           "Только существительные, глаголы или прилагательные в начальной форме, строчными, по одному слову, через запятую. Если слово служебное, бессмысленное или это имя, поставь прочерк.\n"
           "Пример:\npayment: оплата, платёж\ndelete: удалить, удаление, стереть\ninvoice: счёт, накладная\nhasattr: -\n\nСлова:\n"+"\n".join(ws)+"\n\nОтвет:")
        r=gen(p); got={}
        for l in r.splitlines():
            w,_,v=l.partition(":"); w=w.strip(" -*").lower()
            if w in ws: got[w]=v.strip()
        for w in ws: f.write(json.dumps(dict(w=w,ru=got.get(w,"")),ensure_ascii=False)+"\n")
        f.flush()
        if i%200==0: print(i,len(todo),round(time.time()-t),flush=True)
print("done",time.time()-t)
