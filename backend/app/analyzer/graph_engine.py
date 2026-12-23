"""Directed edges point from importer to imported module."""
import networkx as nx

def build_graph(modules, edges):
    graph = nx.DiGraph()
    graph.add_nodes_from(m["id"] for m in modules)
    graph.add_edges_from((e["source"], e["target"]) for e in edges)
    cycles = [sorted(group) for group in nx.strongly_connected_components(graph)
              if len(group) > 1 or any(graph.has_edge(n, n) for n in group)]
    return graph, sorted(cycles)

def impact(graph, node):
    direct = set(graph.predecessors(node)) - {node}
    transitive = nx.ancestors(graph, node) - direct - {node}
    return {"direct": sorted(direct), "transitive": sorted(transitive),
            "total": len(direct | transitive)}
