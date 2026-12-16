"""Render count-bound English phrases decoded by the native Transformer."""
from language import native

NOUN={6:"free fiber",7:"free fibers",8:"reserved fiber",9:"reserved fibers",
      10:"customer",11:"customers",12:"service",13:"services"}


def phrases(workspace,topic,pairs):
    groups=[(3+min(a,2),3+min(b,2)) for a,b in pairs]
    payload=b"G"+b"".join(bytes((topic,x,y)) for x,y in groups)
    rows=native("language_cli",payload,workspace).splitlines()
    output=[]
    for row,(a,b) in zip(rows,pairs,strict=True):
        first,left,join,second,right,end=map(int,row.split())
        if (join,end)!=(14,15):
            raise ValueError("Invalid reply sequence")
        def count(code,value):
            return {3:"no",4:"one",5:str(value)}[code]
        output.append(f"{count(first,a)} {NOUN[left]} and {count(second,b)} {NOUN[right]}")
    return output


def render(response,workspace):
    data=response["result"]
    if response["language"]!="en":
        return
    if response["intent"]=="capacity" and "sections" in data:
        items=data["sections"]
        descriptions=phrases(workspace,1,[(c["free"],c["reserved"]) for c in items.values()])
        lines=[]
        for (name,c),phrase in zip(items.items(),descriptions,strict=True):
            lines.append(f"{name} has {phrase}.")
            for category in ("free","reserved","used","blocked","unknown"):
                spans=c["ranges"].get(category)
                if spans:
                    lines.append(f"  {category.capitalize()} ({c[category]}) · "+", ".join(spans))
        response["answer"]="\n".join(lines)
    elif response["intent"]=="outage":
        phrase,=phrases(workspace,2,[(len(data["customers"]),len(data["affected"]))])
        lines=[f"The outage affects {phrase}."]
        for name,record in data["affected"].items():
            lines.append(f'{name} · {record["customer"]}')
        if data["unknown"]:
            lines.append("Impact unknown for "+", ".join(data["unknown"])+".")
        response["answer"]="\n".join(lines)
    else:
        return
    response["decoder"]="reply-v7"
