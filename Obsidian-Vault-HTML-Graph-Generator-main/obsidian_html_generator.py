import os
import markdown
import json
import re
from collections import defaultdict, deque
import tkinter as tk
from tkinter import filedialog, messagebox

# Global variables to store directories
vault_dir = None
output_dir = None

# Configuration
ROOT_NODE = "rithvik.md"
MAX_DEPTH = 5


def normalize_filename(filename):
    """Normalize filename to lowercase with .md extension."""
    filename = filename.strip().lower()
    if not filename.endswith('.md'):
        filename += '.md'
    return filename


def parse_vault(vault_dir):
    """
    Parse all markdown files in the vault.
    
    Returns:
        tuple: (notes dict, links dict)
        - notes: {filename: {"content": str, "html": str}}
        - links: {source_filename: [target_filenames]}
    """
    notes = {}
    links = defaultdict(list)
    
    print(f"\n[PARSING] Starting vault parse from: {vault_dir}")
    
    for root, _, files in os.walk(vault_dir):
        for file in files:
            if file.endswith('.md'):
                file_path = os.path.join(root, file)
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        content = f.read()
                        html_content = markdown.markdown(content)
                        
                        # Normalize filename key
                        normalized_filename = normalize_filename(file)
                        notes[normalized_filename] = {
                            "content": content,
                            "html": html_content
                        }
                        
                        # Extract links using three common patterns
                        link_patterns = [
                            r'\[\[(.*?)\]\]',              # [[Link]]
                            r'\[([^\]]+)\]\(([^)]+)\)',    # [Link](URL)
                            r'!\[\[(.*?)\]\]'              # ![[Image]]
                        ]
                        
                        for pattern in link_patterns:
                            for match in re.finditer(pattern, content):
                                link = match.group(1)
                                
                                # Clean up the link
                                link = link.split('|')[0]      # Remove pipe aliases
                                link = link.split('#')[0]      # Remove anchors
                                link = link.strip()
                                
                                if link:  # Only add non-empty links
                                    normalized_link = normalize_filename(link)
                                    links[normalized_filename].append(normalized_link)
                
                except Exception as e:
                    print(f"[ERROR] Failed to parse {file_path}: {e}")
    
    print(f"[PARSED] Found {len(notes)} notes")
    return notes, links


def generate_graph_data(notes, links):
    """
    Generate nodes and edges for the graph.
    
    Returns:
        tuple: (nodes list, edges list)
    """
    # Create nodes from all notes - use original filename case for label
    nodes = [
        {
            "id": note_id,
            "label": os.path.splitext(note_id)[0],  # Remove .md extension but keep original case
            "link_count": 0
        }
        for note_id in notes.keys()
    ]
    
    edges = []
    node_link_count = defaultdict(int)
    unmatched_links = []
    
    print(f"\n[LINKING] Matching {sum(len(v) for v in links.values())} links to notes")
    
    # Create edges and count links
    for src, dst_list in links.items():
        node_link_count[src] += len(dst_list)
        
        for dst in dst_list:
            # Check if target exists in notes
            if dst in notes:
                edges.append({"source": src, "target": dst})
                node_link_count[dst] += 1
            else:
                unmatched_links.append((src, dst))
    
    # Log unmatched links
    if unmatched_links:
        print(f"[WARNING] {len(unmatched_links)} unmatched links:")
        for src, dst in unmatched_links[:10]:  # Show first 10
            print(f"  {src} -> {dst}")
        if len(unmatched_links) > 10:
            print(f"  ... and {len(unmatched_links) - 10} more")
    
    # Update nodes with link counts
    for node in nodes:
        node['link_count'] = node_link_count[node['id']]
    
    print(f"[GENERATED] Created {len(nodes)} nodes and {len(edges)} edges")
    
    return nodes, edges


def calculate_depths_from_root(nodes, edges, root_node_id=ROOT_NODE, max_depth=MAX_DEPTH):
    """
    Calculate depth of each node using BFS from root node.
    Depth represents distance in hops from the root node.
    
    Returns:
        dict: {node_id: depth}
    """
    node_depths = {}
    
    # Find all nodes by ID
    node_ids = {node['id'] for node in nodes}
    
    # Check if root node exists
    if root_node_id not in node_ids:
        print(f"[WARNING] Root node '{root_node_id}' not found. Calculating depths from all nodes.")
        # Fallback: all nodes start at depth 0
        for node in nodes:
            node_depths[node['id']] = 0
        return node_depths
    
    print(f"\n[DEPTH] Calculating distances from root: {root_node_id}")
    
    # BFS to calculate depths
    queue = deque([(root_node_id, 0)])
    visited = {root_node_id}
    node_depths[root_node_id] = 0
    
    while queue:
        current_node_id, current_depth = queue.popleft()
        
        if current_depth >= max_depth:
            continue
        
        # Find all connected edges
        connected_edges = [
            edge for edge in edges
            if edge['source'] == current_node_id or edge['target'] == current_node_id
        ]
        
        for edge in connected_edges:
            # Get the next node (opposite end of the edge)
            next_node_id = edge['target'] if edge['source'] == current_node_id else edge['source']
            
            if next_node_id not in visited:
                visited.add(next_node_id)
                next_depth = current_depth + 1
                node_depths[next_node_id] = next_depth
                queue.append((next_node_id, next_depth))
    
    # Nodes not reachable from root get max_depth
    for node in nodes:
        if node['id'] not in node_depths:
            node_depths[node['id']] = max_depth
    
    print(f"[DEPTH] Calculated depths for {len(node_depths)} nodes")
    
    return node_depths


def get_node_color(node_content, color_groups):
    """
    Determine node color based on Obsidian color group queries.
    
    Returns:
        str: Hex color code
    """
    for group in color_groups:
        if group.get('query') and re.search(group['query'], node_content, re.IGNORECASE):
            return group['color']
    return "#aaaaaa";


def rgb_to_hex(rgb):
    """Convert RGB integer to hex color code."""
    return f"#{rgb:06x}"


def get_obsidian_colors(vault_dir):
    """
    Extract color groups from Obsidian graph.json config.
    
    Returns:
        list: Color group configurations
    """
    graph_config_path = os.path.join(vault_dir, '.obsidian', 'graph.json')
    try:
        with open(graph_config_path, 'r') as f:
            graph_config = json.load(f)
        color_groups = graph_config.get('colorGroups', [])
        for group in color_groups:
            if 'color' in group and 'rgb' in group['color']:
                group['color'] = rgb_to_hex(group['color']['rgb'])
        return color_groups
    except Exception as e:
        print(f"[WARNING] Could not load Obsidian colors: {e}")
        return []


def create_html_file(nodes, edges, node_depths, color_groups, output_dir):
    """
    Generate the D3.js visualization HTML file.
    
    Returns:
        str: Path to generated HTML file
    """
    # Add depth and color to nodes
    for node in nodes:
        node['depth'] = node_depths.get(node['id'], MAX_DEPTH)
        node['color'] = get_node_color(nodes[0]['id'], color_groups)  # Placeholder - would need content
    
    # Validate edges reference valid nodes
    valid_node_ids = {node['id'] for node in nodes}
    validated_edges = []
    invalid_edges = []
    
    for edge in edges:
        if edge['source'] in valid_node_ids and edge['target'] in valid_node_ids:
            validated_edges.append(edge)
        else:
            invalid_edges.append(edge)
    
    if invalid_edges:
        print(f"[WARNING] Removing {len(invalid_edges)} edges with invalid nodes")
    
    print(f"[VALIDATING] Using {len(validated_edges)} valid edges")
    
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <style>
            body {{ margin: 0; padding: 0; overflow: hidden; background-color: #1e1e1e; }}
            .node {{ cursor: move; }}
            .link {{ stroke: #999; stroke-opacity: 0.6; transition: stroke 0.3s, stroke-opacity 0.3s; }}
            text {{ font-family: Arial, sans-serif; font-size: 12px; pointer-events: none; fill: #888; text-anchor: middle; transition: opacity 0.5s, fill 0.5s, font-size 0.5s, transform 0.5s; }}
            svg {{ width: 100vw; height: 100vh; }}
            
            circle {{ transition: opacity 0.3s, r 0.3s; }}
            
            .dimmed {{ opacity: 0.1; }}
            .highlight {{ opacity: 1; }}
            .connected-link {{ stroke: #9966ff; stroke-opacity: 0.8; }}
        </style>
    </head>
    <body>
        <div id="graph"></div>
        <script src="https://d3js.org/d3.v5.min.js"></script>
        <script>
            var nodes = {json.dumps(nodes)};
            var links = {json.dumps(validated_edges)};
            var colorGroups = {json.dumps(color_groups)};
            
            // Node depth settings
            const NODE_DEPTH = {MAX_DEPTH};

            var width = window.innerWidth;
            var height = window.innerHeight;

            var svg = d3.select("#graph")
                .append("svg")
                .attr("width", width)
                .attr("height", height);

            // Add arrow marker definitions
            svg.append("defs").selectAll("marker")
                .data(["arrowhead"])
                .enter().append("marker")
                .attr("id", d => d)
                .attr("markerWidth", 10)
                .attr("markerHeight", 10)
                .attr("refX", 15)
                .attr("refY", 3)
                .attr("orient", "auto")
                .append("polygon")
                .attr("points", "0 0, 10 3, 0 6")
                .attr("fill", "#999");

            var g = svg.append("g");

            var zoom = d3.zoom()
                .scaleExtent([0.1, 4])
                .on("zoom", zoomed);

            svg.call(zoom);

            function zoomed() {{
                g.attr("transform", d3.event.transform);
            }}

            function customForce(alpha) {{
                const centerX = width / 2;
                const centerY = height / 2;
                const strength = 0.05;

                for (let i = 0; i < nodes.length; i++) {{
                    const node = nodes[i];
                    node.vx += (centerX - node.x) * strength * alpha;
                    node.vy += (centerY - node.y) * strength * alpha;
                }}
            }}

            var simulation = d3.forceSimulation(nodes)
                .force("link", d3.forceLink(links).id(d => d.id).distance(d => {{
                    const sourceLinks = links.filter(link => link.source.id === d.source.id || link.target.id === d.source.id).length;
                    const targetLinks = links.filter(link => link.source.id === d.target.id || link.target.id === d.target.id).length;
                    return Math.min(150, Math.max(50, (sourceLinks + targetLinks) * 10));
                }}))
                .force("charge", d3.forceManyBody().strength(-300))
                .force("center", d3.forceCenter(width / 2, height / 2))
                .force("custom", customForce)
                .force("collision", labelCollision())
                .alphaDecay(0.02)
                .alphaMin(0.001)
                .on("tick", ticked);

            var link = g.append("g")
                .attr("class", "links")
                .selectAll("line")
                .data(links)
                .enter().append("line")
                .attr("class", "link")
                .attr("marker-end", "url(#arrowhead)");

            var node = g.append("g")
                .attr("class", "nodes")
                .selectAll("circle")
                .data(nodes)
                .enter().append("circle")
                .attr("class", "node")
                .attr("r", function(d) {{
                    // Scale node size based on depth
                    var depthMultiplier = 1.0;
                    if (d.depth === 0) {{
                        depthMultiplier = 3;  // Largest for root node
                    }} else if (d.depth === 1) {{
                        depthMultiplier = 2; // Medium for depth 1
                    }}
                    // depth 2+ stay at 1.0x (current size)
                    
                    var radius = (5 + Math.sqrt(d.link_count)) * depthMultiplier;
                    return radius;
                }})
                .attr("fill", function(d) {{
                    return d.color;
                }})
                .on("mouseenter", function(d) {{
                    // Find connected nodes and edges
                    const connectedNodeIds = new Set([d.id]);
                    const connectedEdges = [];
                    
                    links.forEach(link => {{
                        if (link.source.id === d.id || link.target.id === d.id) {{
                            connectedEdges.push(link);
                            connectedNodeIds.add(link.source.id);
                            connectedNodeIds.add(link.target.id);
                        }}
                    }});
                    
                    // Change hovered node to purple
                    d3.select(this).attr("fill", "#9966ff");
                    
                    // Change text for hovered node to white and move down
                    text.filter(text_d => text_d.id === d.id)
                        .style("fill", "#fff")
                        .style("transform", "translateY(5px)")
                        .style("font-size", "14px");
                    
                    // Dim non-connected nodes and text
                    node.classed("dimmed", function(node_d) {{
                        return !connectedNodeIds.has(node_d.id);
                    }});
                    
                    text.classed("dimmed", function(text_d) {{
                        return !connectedNodeIds.has(text_d.id);
                    }});
                    
                    // Highlight connected links, dim non-connected
                    link.classed("connected-link", function(link_d) {{
                        return connectedEdges.includes(link_d);
                    }}).classed("dimmed", function(link_d) {{
                        return !connectedEdges.includes(link_d);
                    }});
                }})
                .on("mouseleave", function(d) {{
                    // Restore original color
                    d3.select(this).attr("fill", function() {{ return d.color; }});
                    
                    // Restore text to grey and original position
                    text.filter(text_d => text_d.id === d.id)
                        .style("fill", "#888")
                        .style("transform", "translateY(0px)")
                        .style("font-size", "12px");
                    
                    // Remove all highlights and dimming
                    node.classed("dimmed", false);
                    text.classed("dimmed", false);
                    link.classed("connected-link", false);
                    link.classed("dimmed", false);
                }})
                .call(d3.drag()
                    .on("start", dragstarted)
                    .on("drag", dragged)
                    .on("end", dragended));

            var text = g.append("g")
                .attr("class", "texts")
                .selectAll("text")
                .data(nodes)
                .enter().append("text")
                .attr("x", 0)
                .attr("y", 20)
                .attr("dy", 0)
                .text(d => d.label)
                .on("mouseenter", function(d) {{
                    // Change text to white and move down
                    d3.select(this)
                        .attr("fill", "#fff")
                        .attr("dy", 5);
                }})
                .on("mouseleave", function(d) {{
                    // Return text to grey and original position
                    d3.select(this)
                        .attr("fill", "#888")
                        .attr("dy", 0);
                }});

            function ticked() {{
                link
                    .attr("x1", d => d.source.x)
                    .attr("y1", d => d.source.y)
                    .attr("x2", d => d.target.x)
                    .attr("y2", d => d.target.y);

                node
                    .attr("cx", d => d.x)
                    .attr("cy", d => d.y);

                text
                    .attr("x", d => d.x)
                    .attr("y", function(d) {{
                        // Calculate text padding based on node depth multiplier
                        let depthMultiplier = 1.0;
                        if (d.depth === 0) {{
                            depthMultiplier = 3;  // Largest for root node
                        }} else if (d.depth === 1) {{
                            depthMultiplier = 2; // Medium for depth 1
                        }}
                        
                        // Calculate node radius
                        const radius = (5 + Math.sqrt(d.link_count)) * depthMultiplier;
                        // Position text below node with padding proportional to size
                        return d.y + radius + 10;
                    }});
            }}

            function dragstarted(d) {{
                if (!d3.event.active) simulation.alphaTarget(0.3).restart();
                d.fx = d.x;
                d.fy = d.y;
            }}

            function dragged(d) {{
                d.fx = d3.event.x;
                d.fy = d3.event.y;
            }}

            function dragended(d) {{
                if (!d3.event.active) simulation.alphaTarget(0);
                d.fx = null;
                d.fy = null;
            }}

            function labelCollision() {{
                var alpha = 0.5;
                return function() {{
                    for (var i = 0; i < nodes.length; i++) {{
                        for (var j = i + 1; j < nodes.length; j++) {{
                            var nodeA = nodes[i];
                            var nodeB = nodes[j];
                            if (nodeA === nodeB) continue;

                            var dx = nodeA.x - nodeB.x;
                            var dy = nodeA.y - nodeB.y;
                            var distance = Math.sqrt(dx * dx + dy * dy);
                            var minDistance = 20;

                            if (distance < minDistance) {{
                                var moveFactor = (minDistance - distance) / distance * alpha;
                                var mx = dx * moveFactor;
                                var my = dy * moveFactor;
                                nodeA.x += mx;
                                nodeA.y += my;
                                nodeB.x -= mx;
                                nodeB.y -= my;
                            }}
                        }}
                    }}
                }};
            }}

        </script>
    </body>
    </html>
    """
    
    output_file = os.path.join(output_dir, 'vault_graph.html')
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(html_content)
    
    print(f"[SUCCESS] HTML file created: {output_file}\n")
    return os.path.abspath(output_file)


def create_html():
    """Main function to generate the graph HTML."""
    global vault_dir, output_dir
    if not vault_dir:
        messagebox.showerror("Error", "Please select the vault directory first.")
        return
    if not output_dir:
        messagebox.showerror("Error", "Please select the output directory first.")
        return

    try:
        # Parse vault
        notes, links = parse_vault(vault_dir)
        
        # Generate graph data
        nodes, edges = generate_graph_data(notes, links)
        
        # Calculate node depths from root
        node_depths = calculate_depths_from_root(nodes, edges)
        
        # Get colors from Obsidian config
        color_groups = get_obsidian_colors(vault_dir)
        
        # Create HTML file
        output_file = create_html_file(nodes, edges, node_depths, color_groups, output_dir)
        
        messagebox.showinfo("Success", f"HTML file created: {output_file}")
    except Exception as e:
        messagebox.showerror("Error", f"An error occurred: {e}")
        import traceback
        traceback.print_exc()


def select_vault_directory():
    """Open directory selection dialog for vault."""
    global vault_dir
    vault_dir = filedialog.askdirectory(title="Select Obsidian Vault Directory")
    if vault_dir:
        messagebox.showinfo("Vault Directory", f"Vault directory selected: {vault_dir}")


def select_output_directory():
    """Open directory selection dialog for output."""
    global output_dir
    output_dir = filedialog.askdirectory(title="Select Output Directory")
    if output_dir:
        messagebox.showinfo("Output Directory", f"Output directory selected: {output_dir}")


def open_support_link():
    """Open support/donation link."""
    import webbrowser
    webbrowser.open("https://buymeacoffee.com/oscarch")


# GUI Setup
if __name__ == "__main__":
    root = tk.Tk()
    root.title("Obsidian Vault Graph Generator (Refactored)")
    root.geometry("300x250")
    root.resizable(False, False)

    frame = tk.Frame(root)
    frame.pack(pady=20)

    btn_select_vault = tk.Button(frame, text="Select Vault Directory", command=select_vault_directory)
    btn_select_vault.pack(pady=10)

    btn_select_output = tk.Button(frame, text="Select Output Directory", command=select_output_directory)
    btn_select_output.pack(pady=10)

    btn_create = tk.Button(frame, text="Create", command=create_html)
    btn_create.pack(pady=10)

    btn_support = tk.Button(frame, text="Consider supporting me", command=open_support_link)
    btn_support.pack(pady=10)

    root.mainloop()
