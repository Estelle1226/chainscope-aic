/* ChainScope 冲击传导算法（浏览器 / Node 双端）
 * 与 src/calc/propagation.py 的 propagate_shock 逐行对应：
 * BFS 队列，路径影响 = shock_pct × 各边 value_share 连乘；
 * 单条边权重 < min_weight 截断；同一节点多条路径取 |影响| 最大者。
 * 跨语言一致性由 tests/test_sim_parity.py 验证。
 */
(function (root, factory) {
  const api = factory();
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.ChainSim = api;
})(typeof self !== "undefined" ? self : this, function () {
  function propagateShock(graph, startNode, shockPct, maxHops, minWeight) {
    const nodeIds = new Set(graph.nodes.map((n) => n.id));
    if (!nodeIds.has(startNode)) throw new Error(`unknown node '${startNode}'`);
    const impacts = { [startNode]: Number(shockPct) };
    const frontier = [[startNode, Number(shockPct), 0]];
    let head = 0;
    while (head < frontier.length) {
      const [node, carried, hops] = frontier[head++];
      if (hops >= maxHops) continue;
      for (const edge of graph.edges) {
        if (edge.from !== node) continue;
        const w = Number(edge.value_share);
        if (Math.abs(w) < minWeight) continue;
        const impact = carried * w;
        const nxt = edge.to;
        const prev = Object.prototype.hasOwnProperty.call(impacts, nxt) ? impacts[nxt] : 0.0;
        if (Math.abs(impact) > Math.abs(prev)) impacts[nxt] = impact;
        frontier.push([nxt, impact, hops + 1]);
      }
    }
    return impacts;
  }
  return { propagateShock };
});
