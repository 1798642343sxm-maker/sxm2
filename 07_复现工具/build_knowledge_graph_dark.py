# -*- coding: utf-8 -*-
"""Dark dashboard-style knowledge graph, based on the KPD layout reference."""
import argparse
import json
from pathlib import Path

from build_knowledge_graph import parse_nodes, parse_edges, thin_edges, TYPE_COLORS, TYPE_LABELS

BASE = Path(__file__).resolve().parents[1]
OUT = BASE / "05_图谱与量化成果" / "知识图谱.html"

TYPE_ORDER = list(TYPE_COLORS.keys())


def main(output_path=None):
    output = Path(output_path).resolve() if output_path else OUT
    nodes, order = parse_nodes()
    edges, dangling = parse_edges(nodes)
    edges = thin_edges(edges)
    for n in nodes.values():
        n["deg"] = 0
    for e in edges:
        nodes[e["from"]]["deg"] += 1
        nodes[e["to"]]["deg"] += 1

    node_arr = []
    for node_id in order:
        n = nodes[node_id]
        node_arr.append({
            "id": n["id"], "label": n["label"], "group": n["type"],
            "size": 12 + min(30, n["deg"] * 0.60),
            "color": TYPE_COLORS[n["type"]],
            "borderWidth": 0,
            "title": f'{TYPE_LABELS[n["type"]]} · {n["label"]}',
        })
    edge_arr = [{"from": e["from"], "to": e["to"], "label": e["label"]} for e in edges]
    groups = {k: {"color": TYPE_COLORS[k]} for k in TYPE_ORDER}
    counts = {k: 0 for k in TYPE_ORDER}
    for n in nodes.values():
        counts[n["type"]] += 1

    sidebar = '<div class="type-row active" data-type="__all__"><span class="dot all"></span><span>全部</span><b>%d</b></div>' % len(order)
    for k in TYPE_ORDER:
        sidebar += (
            '<div class="type-row" data-type="%s"><span class="dot" style="background:%s"></span>'
            '<span>%s</span><b>%d</b></div>' % (k, TYPE_COLORS[k], TYPE_LABELS[k], counts[k])
        )

    html = TEMPLATE.replace("__NNODES__", str(len(order)))
    html = html.replace("__NEDGES__", str(len(edges)))
    html = html.replace("__SIDEBAR__", sidebar)
    html = html.replace("__GROUPS__", json.dumps(groups, ensure_ascii=False))
    html = html.replace("__NODES__", json.dumps(node_arr, ensure_ascii=False))
    html = html.replace("__EDGES__", json.dumps(edge_arr, ensure_ascii=False))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")
    print(f"nodes = {len(order)}")
    print(f"edges = {len(edges)}")
    print(f"dangling = {len(dangling)}")
    print(f"written = {output}")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>世界设计史知识基础设施 · 知识图谱</title>
<script src="https://cdn.jsdelivr.net/npm/vis-network@9.1.9/standalone/umd/vis-network.min.js"></script>
<style>
  :root{
    --bg:#07111f;--panel:#0b1a2d;--panel2:#0e2036;--line:#1c3350;
    --text:#e8eef7;--muted:#8ba0bb;--accent:#7fb6ff;--accent2:#3f7fb8;
  }
  *{box-sizing:border-box}
  html,body{margin:0;height:100%;background:var(--bg);color:var(--text);
    font-family:'Segoe UI','Microsoft YaHei',system-ui,sans-serif}
  a{color:inherit;text-decoration:none}
  .wrap{max-width:1680px;margin:0 auto;padding:0 26px 26px}
  header{display:flex;align-items:center;justify-content:space-between;
    height:86px;border-bottom:1px solid var(--line)}
  .brand{display:flex;align-items:center;gap:14px}
  .logo{width:56px;height:56px;border-radius:12px;background:#fff;color:#0a1a2e;
    display:flex;align-items:center;justify-content:center;font-weight:800;font-size:18px;letter-spacing:.5px}
  .brand h1{font-size:19px;margin:0 0 3px;font-weight:600}
  .brand .sub{font-size:11px;color:var(--muted);letter-spacing:2px;text-transform:uppercase}
  nav{display:flex;gap:30px;font-size:14px;color:#c8d5e6}
  nav a{opacity:.85}
  nav a.active{color:#fff;border-bottom:2px solid var(--accent);padding-bottom:6px}
  .panel{margin-top:26px;border:1px solid var(--line);border-radius:14px;background:var(--panel);
    overflow:hidden;box-shadow:0 20px 60px rgba(0,0,0,.28)}
  .stats{display:flex;align-items:center;justify-content:space-between;
    padding:16px 20px;border-bottom:1px solid var(--line);background:var(--panel2)}
  .stats .left{display:flex;gap:26px;font-size:14px;color:var(--muted)}
  .stats .left b{color:#fff;font-size:17px;margin-left:4px}
  .stats .right{display:flex;gap:8px}
  .stats button{background:transparent;border:1px solid #36506e;color:#dbe7f5;
    border-radius:6px;padding:7px 17px;font-size:13px;cursor:pointer}
  .stats button:hover{border-color:var(--accent);color:#fff}
  .body{display:grid;grid-template-columns:276px 1fr;min-height:720px}
  aside{border-right:1px solid var(--line);padding:20px 18px;background:#091727}
  .search-label{font-size:12px;color:var(--muted);margin:4px 0 8px}
  .search{width:100%;background:#0a1a2c;border:1px solid #29415d;border-radius:8px;
    color:var(--text);padding:12px 12px;font-size:13px;outline:none}
  .search::placeholder{color:#5f748f}
  .type-title{font-size:12px;color:var(--muted);margin:24px 0 10px}
  .type-list{display:flex;flex-direction:column;gap:2px}
  .type-row{display:flex;align-items:center;gap:10px;padding:9px 8px;border-radius:7px;
    font-size:13px;color:#c8d5e6;cursor:pointer;user-select:none}
  .type-row:hover{background:#0f243b}
  .type-row.active{background:#122b46;color:#fff}
  .type-row b{margin-left:auto;font-weight:500;color:var(--muted);font-size:12px}
  .dot{width:10px;height:10px;border-radius:50%;flex:0 0 auto;box-shadow:0 0 10px rgba(255,255,255,.12)}
  .dot.all{background:#aab7c8}
  #graph{width:100%;height:100%;min-height:720px;background:var(--bg)}
  .hint{position:absolute;right:22px;bottom:14px;font-size:11px;color:#4f6580}
  .canvas{position:relative}
  @media(max-width:980px){nav{display:none}.body{grid-template-columns:230px 1fr}}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="brand">
      <div class="logo">KDS</div>
      <div>
        <h1>世界设计史知识基础设施</h1>
        <div class="sub">World Design History Knowledge Distillation</div>
      </div>
    </div>
    <nav>
      <a href="#">总览</a><a href="#">结构</a><a href="#">书目</a>
      <a href="#" class="active">图谱</a><a href="#">技术路径</a><a href="#">进展</a><a href="#">下一步</a>
    </nav>
  </header>

  <section class="panel">
    <div class="stats">
      <div class="left">
        <span>节点<b>__NNODES__</b></span>
        <span>可视化关系<b>__NEDGES__</b></span>
        <span>类型<b>15</b></span>
      </div>
      <div class="right">
        <button onclick="zoom(0.8)">缩小</button>
        <button onclick="fit()">复位</button>
        <button onclick="zoom(1.25)">放大</button>
      </div>
    </div>
    <div class="body">
      <aside>
        <div class="search-label">搜索标题、英文名或标签</div>
        <input class="search" id="search" placeholder="例如：地图、Playfair" oninput="doSearch()">
        <div class="type-title">知识元类型</div>
        <div class="type-list" id="typeList">__SIDEBAR__</div>
      </aside>
      <div class="canvas">
        <div id="graph"></div>
        <div class="hint">拖动平移 · 滚轮缩放 · 点击节点查看关系</div>
      </div>
    </div>
  </section>
</div>

<script>
if (typeof vis === 'undefined') { document.body.innerHTML = '<p style="color:#fff;padding:40px">无法加载图形库，请检查网络。</p>'; }
else {
  var GROUPS = __GROUPS__;
  var NODES_DATA = __NODES__;
  var EDGES_DATA = __EDGES__;
  var nodes = new vis.DataSet(NODES_DATA);
  var edges = new vis.DataSet(EDGES_DATA);
  var activeType = null;
  var network = new vis.Network(document.getElementById('graph'), {nodes:nodes, edges:edges}, {
    nodes:{shape:'dot',borderWidth:0,font:{size:0},scaling:{min:4,max:28}},
    edges:{arrows:{to:{enabled:true,scaleFactor:0.3}},smooth:{enabled:true,type:'dynamic'},
      color:{color:'#31465e',highlight:'#7fb6ff',opacity:0.55},width:0.8,hoverWidth:2},
    groups:GROUPS,
    physics:{stabilization:{enabled:true,iterations:320,updateInterval:25},
      barnesHut:{gravitationalConstant:-5200,springLength:120,springConstant:0.0014,damping:0.09,avoidOverlap:0.25}},
    interaction:{hover:true,tooltipDelay:120,hideEdgesOnDrag:true,keyboard:true}
  });
  function fit(){ network.fit({animation:{duration:400}}); }
  function zoom(f){ network.moveTo({scale:network.getScale()*f,animation:{duration:220}}); }
  window.fit=fit; window.zoom=zoom;
  function apply(type){
    var vn=[],ve=[],visible={};
    NODES_DATA.forEach(function(n){ if(!type || n.group===type){vn.push(n);visible[n.id]=true;} });
    EDGES_DATA.forEach(function(e){ if(visible[e.from]&&visible[e.to]) ve.push(e); });
    nodes=new vis.DataSet(vn); edges=new vis.DataSet(ve);
    network.setData({nodes:nodes,edges:edges});
    network.stabilize(140);
  }
  document.querySelectorAll('.type-row').forEach(function(row){
    row.addEventListener('click',function(){
      var t=row.getAttribute('data-type');
      activeType=(t==='__all__')?null:t;
      document.querySelectorAll('.type-row').forEach(function(r){r.classList.toggle('active',r===row);});
      apply(activeType);
    });
  });
  function doSearch(){
    var q=document.getElementById('search').value.trim().toLowerCase();
    if(!q){network.unselectAll();return;}
    var ids=nodes.get({filter:function(n){return n.label.toLowerCase().indexOf(q)>=0;}}).map(function(n){return n.id;});
    network.selectNodes(ids);
    if(ids.length) network.focus(ids[0],{scale:1.2,animation:{duration:400}});
  }
  window.doSearch=doSearch;
  network.on('click',function(p){ if(p.nodes.length){ network.focus(p.nodes[0],{scale:1.3,animation:{duration:350}}); } });
}
</script>
</body>
</html>
"""

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="生成深色仪表盘知识图谱")
    parser.add_argument("--output", help="输出 HTML 路径；默认写入项目根目录")
    args = parser.parse_args()
    main(args.output)
