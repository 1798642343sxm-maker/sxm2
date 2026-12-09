# -*- coding: utf-8 -*-
"""Build the design-history knowledge graph HTML from Markdown cards."""
import json
import math
import re
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
CARD_ROOT = BASE / "04_知识库数据" / "知识卡"
OUT = BASE / "05_图谱与量化成果" / "知识图谱.html"

TYPE_COLORS = {
    "person": "#4E79A7", "family": "#F28E2B", "institution": "#59A14F",
    "political-entity": "#E15759", "civilization": "#B07AA1", "culture": "#76B7B2",
    "place": "#EDC948", "building": "#B6992D", "work": "#FF9DA7",
    "publication": "#9C755F", "archive": "#BAB0AC", "term": "#1F77B4",
    "concept": "#6B6ECF", "event": "#D62728", "procedure": "#2CA02C",
}
TYPE_LABELS = {
    "person": "人物", "family": "家族", "institution": "机构",
    "political-entity": "政治主体", "civilization": "文明", "culture": "文化",
    "place": "地点", "building": "建筑", "work": "作品",
    "publication": "出版物", "archive": "档案", "term": "术语",
    "concept": "观念", "event": "事件", "procedure": "工序",
}
EDGE_LIMIT = 1800
LINK_RE = re.compile(r"^\s*-\s*\[[^\]]+\]\(([^)]+?\.md)\)\s*(?:[:：]\s*(.+?))?\s*$")


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def parse_nodes():
    nodes = {}
    order = []
    for path in sorted(CARD_ROOT.rglob("*.md")):
        rel = path.relative_to(CARD_ROOT).as_posix()
        text = read_text(path)
        title = path.stem
        typ = "term"
        m = re.search(r"(?m)^title:\s*(.+?)\s*$", text)
        if m:
            title = m.group(1)
        m = re.search(r"(?m)^type:\s*(.+?)\s*$", text)
        if m:
            typ = m.group(1)
        if typ not in TYPE_COLORS:
            typ = "term"
        nodes[rel] = {"id": rel, "label": title, "type": typ, "deg": 0}
        order.append(rel)
    return nodes, order


def parse_edges(nodes):
    edges, dangling = [], []
    for path in sorted(CARD_ROOT.rglob("*.md")):
        text = read_text(path)
        src = path.relative_to(CARD_ROOT).as_posix()
        for line in text.replace("\r\n", "\n").split("\n"):
            m = LINK_RE.match(line)
            if not m:
                continue
            target, label = m.group(1).strip(), (m.group(2) or "related").strip()
            full = (path.parent / target).resolve()
            try:
                tgt = full.relative_to(CARD_ROOT.resolve()).as_posix()
            except ValueError:
                continue
            if tgt in nodes:
                edges.append({"from": src, "to": tgt, "label": label})
            else:
                dangling.append(f"{src}  ->  {tgt}")
    return edges, dangling


def thin_edges(edges):
    if len(edges) <= EDGE_LIMIT:
        return edges
    seen, thin = set(), []
    all_edges = list(edges)
    for i in range(EDGE_LIMIT):
        e = all_edges[int(math.floor(i * len(all_edges) / EDGE_LIMIT))]
        key = tuple(sorted((e["from"], e["to"])))
        if key not in seen:
            seen.add(key)
            thin.append(e)
    covered = set()
    for e in thin:
        covered.add(e["from"])
        covered.add(e["to"])
    for node_id in sorted({e["from"] for e in all_edges} | {e["to"] for e in all_edges}):
        if len(thin) >= EDGE_LIMIT:
            break
        if node_id in covered:
            continue
        for e in all_edges:
            if e["from"] == node_id or e["to"] == node_id:
                key = tuple(sorted((e["from"], e["to"])))
                if key not in seen:
                    seen.add(key)
                    thin.append(e)
                    covered.add(e["from"])
                    covered.add(e["to"])
                break
    return thin


def main():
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
        size = 18 + min(50, n["deg"] * 0.8)
        node_arr.append({
            "id": n["id"], "label": n["label"], "group": n["type"],
            "size": size, "color": TYPE_COLORS[n["type"]],
            "borderWidth": 2, "title": TYPE_LABELS[n["type"]],
        })
    edge_arr = [{"from": e["from"], "to": e["to"], "label": e["label"]} for e in edges]
    groups = {k: {"color": v} for k, v in TYPE_COLORS.items()}
    counts = {k: 0 for k in TYPE_COLORS}
    for n in nodes.values():
        counts[n["type"]] += 1
    legend = "".join(
        f'<span class="chip" data-type="{k}" style="border-color:{TYPE_COLORS[k]}">'
        f'<i style="background:{TYPE_COLORS[k]}"></i>{TYPE_LABELS[k]} ({counts[k]})</span>'
        for k in TYPE_COLORS
    )

    html = TEMPLATE.replace("__NNODES__", str(len(order)))
    html = html.replace("__NEDGES__", str(len(edges)))
    html = html.replace("__LEGEND__", legend)
    html = html.replace("__GROUPS__", json.dumps(groups, ensure_ascii=False))
    html = html.replace("__NODES__", json.dumps(node_arr, ensure_ascii=False))
    html = html.replace("__EDGES__", json.dumps(edge_arr, ensure_ascii=False))
    OUT.write_text(html, encoding="utf-8")
    print(f"nodes = {len(order)}")
    print(f"edges = {len(edges)}")
    print(f"dangling = {len(dangling)}")
    print(f"written = {OUT}")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>《世界设计史》知识图谱</title>
<script src="https://cdn.jsdelivr.net/npm/vis-network@9.1.9/standalone/umd/vis-network.min.js"></script>
<style>
  html,body{margin:0;height:100%;font-family:'Segoe UI','Microsoft YaHei',sans-serif;background:#000;color:#333}
  #bar{position:fixed;top:0;left:0;right:0;z-index:10;background:#fff;border-bottom:1px solid #e0e0e0;padding:8px 12px;box-shadow:0 1px 4px rgba(0,0,0,.06)}
  #bar h1{font-size:16px;margin:0 0 6px;font-weight:600}
  #bar .sub{font-size:12px;color:#888;margin-bottom:8px}
  #legend{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:8px}
  .chip{display:inline-flex;align-items:center;gap:5px;padding:2px 8px;border:1px solid #ddd;border-radius:12px;font-size:12px;cursor:pointer;background:#fff;user-select:none}
  .chip.off{opacity:.3}
  .chip i{width:9px;height:9px;border-radius:50%;display:inline-block}
  #toolbar{display:flex;gap:6px;flex-wrap:wrap}
  input,button{font-family:inherit}
  input{padding:4px 8px;border:1px solid #ccc;border-radius:6px;font-size:13px;min-width:180px}
  button{padding:5px 10px;border:1px solid #ccc;border-radius:6px;background:#fff;cursor:pointer;font-size:13px}
  button:hover{background:#f0f0f0}
  #graph{position:absolute;top:118px;left:0;right:0;bottom:0;background:#000}
  #info{position:fixed;top:120px;right:12px;width:320px;max-height:60vh;overflow:auto;background:#fff;border:1px solid #ddd;border-radius:8px;box-shadow:0 4px 16px rgba(0,0,0,.12);padding:12px;font-size:13px;display:none;z-index:9}
  #info h3{margin:0 0 4px;font-size:14px}
  #info .t{color:#888;font-size:12px;margin-bottom:8px}
  #info ul{margin:0;padding:0;list-style:none}
  #info li{padding:3px 0;border-bottom:1px solid #f2f2f2}
  #info .rel{color:#888;font-size:12px}
  #offline{display:none;position:fixed;top:60px;left:50%;transform:translateX(-50%);background:#fdecea;color:#b71c1c;padding:8px 16px;border-radius:8px;z-index:20}
</style>
</head>
<body>
<div id="bar">
  <h1>《世界设计史》知识图谱</h1>
  <div class="sub">节点 __NNODES__ · 关系 __NEDGES__ · 悬停看类型 · 点击节点看关系 · 拖动平移 · 滚轮缩放</div>
  <div id="legend">__LEGEND__</div>
  <div id="toolbar">
    <input id="search" placeholder="搜索节点…" oninput="search()">
    <button onclick="toggleLabels()">关系标签</button>
    <button onclick="network.fit({animation:{duration:400}})">适应视图</button>
    <button onclick="resetFilter()">重置筛选</button>
  </div>
</div>
<div id="offline">无法加载图形库（vis-network），请检查网络连接后刷新。</div>
<div id="graph"></div>
<div id="info"></div>
<script>
if (typeof vis === 'undefined') { document.getElementById('offline').style.display='block'; }
else {
  var GROUPS = __GROUPS__;
  var NODES_DATA = __NODES__;
  var EDGES_DATA = __EDGES__;
  var nodes = new vis.DataSet(NODES_DATA);
  var edges = new vis.DataSet(EDGES_DATA);
  var hiddenTypes = {};
  var showLabels = false;
  var options = {
    nodes: { shape:'dot', borderWidth:1, font:{size:12, color:'#f5f5f5', face:'Segoe UI'} },
    edges: { arrows:{to:{enabled:true, scaleFactor:0.45}}, smooth:{enabled:true, type:'dynamic'}, color:{color:'#9fb3c8', highlight:'#ffd166', opacity:0.65}, width:1, hoverWidth:2.5, font:{size:0, align:'middle', color:'#ddd', background:'#111'} },
    groups: GROUPS,
    physics: { stabilization:{enabled:true, iterations:260, updateInterval:25}, barnesHut:{gravitationalConstant:-5000, springLength:130, springConstant:0.0012, damping:0.08, avoidOverlap:0.35} },
    interaction: { hover:true, tooltipDelay:100, hideEdgesOnDrag:true, navigationButtons:true, keyboard:true }
  };
  var network = new vis.Network(document.getElementById('graph'), {nodes:nodes, edges:edges}, options);
  network.on('click', function(params){
    var info = document.getElementById('info');
    if (params.nodes.length){
      var id = params.nodes[0], n = nodes.get(id), rels = [];
      edges.forEach(function(e){
        if (e.from === id) rels.push({dir:'→', other:e.to, label:e.label});
        else if (e.to === id) rels.push({dir:'←', other:e.from, label:e.label});
      });
      var html = '<h3>' + n.label + '</h3><div class="t">' + n.group + ' · ' + rels.length + ' 条关系</div><ul>';
      rels.forEach(function(r){
        var other = nodes.get(r.other);
        html += '<li>' + r.dir + ' <b>' + (other ? other.label : r.other) + '</b> <span class="rel">' + r.label + '</span></li>';
      });
      html += '</ul>';
      info.innerHTML = html;
      info.style.display = 'block';
    } else {
      info.style.display = 'none';
    }
  });
  network.on('click', function(p){ if(p.nodes.length===0){ document.getElementById('info').style.display='none'; } });
  window.search = function(){
    var q = document.getElementById('search').value.trim().toLowerCase();
    if(!q){ network.unselectAll(); return; }
    var ids = nodes.get({filter:function(n){ return n.label.toLowerCase().indexOf(q)>=0; }}).map(function(n){return n.id;});
    network.selectNodes(ids);
    if(ids.length){ network.focus(ids[0], {scale:1.1, animation:{duration:400}}); }
  };
  window.toggleLabels = function(){
    showLabels = !showLabels;
    network.setOptions({ edges:{ font:{ size: showLabels ? 8 : 0 } } });
  };
  function applyFilter(){
    var vn = [], ve = [];
    NODES_DATA.forEach(function(n){ if(!hiddenTypes[n.group]) vn.push(n); });
    EDGES_DATA.forEach(function(e){
      var s = nodes.get(e.from), t = nodes.get(e.to);
      if(s && t && !hiddenTypes[s.group] && !hiddenTypes[t.group]) ve.push(e);
    });
    network.setData({nodes:new vis.DataSet(vn), edges:new vis.DataSet(ve)});
    network.stabilize(120);
  }
  window.resetFilter = function(){
    hiddenTypes = {};
    document.querySelectorAll('.chip').forEach(function(c){ c.classList.remove('off'); });
    network.setData({nodes:new vis.DataSet(NODES_DATA), edges:new vis.DataSet(EDGES_DATA)});
    network.stabilize(120);
  };
  document.querySelectorAll('.chip').forEach(function(c){
    c.addEventListener('click', function(){
      var t = c.getAttribute('data-type');
      if(hiddenTypes[t]){ delete hiddenTypes[t]; c.classList.remove('off'); }
      else { hiddenTypes[t]=true; c.classList.add('off'); }
      applyFilter();
    });
  });
}
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
