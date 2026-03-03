import tkinter as tk
from tkinter import ttk
import time
import random
import math
import heapq
from collections import deque

# Constants
WIDTH = 900
HEIGHT = 650
FPS = 30
SEED = 42

# Weather settings
WEATHER_STATES = [
    ("Clear", 1.0),
    ("Light Rain", 0.9),
    ("Heavy Rain", 0.8),
    ("Fog", 0.85),
    ("Storm", 0.7),
]

# Vehicle colors for variety
VEHICLE_COLORS = [
    '#e74c3c',  # Red
    '#3498db',  # Blue
    '#2ecc71',  # Green
    '#f39c12',  # Orange
    '#9b59b6',  # Purple
    '#1abc9c',  # Teal
    '#e91e63',  # Pink
    '#00bcd4',  # Cyan
    '#ffeb3b',  # Yellow
    '#795548',  # Brown
]

class TrafficLight:
    """Traffic light that cycles between green and red"""
    def __init__(self, intersection, cycle_time=5.0):
        self.intersection = intersection
        self.cycle_time = cycle_time  # Seconds per phase
        self.timer = random.uniform(0, cycle_time)  # Random start
        # Direction: 'horizontal' or 'vertical' - which direction has green
        self.green_direction = random.choice(['horizontal', 'vertical'])
        
    def update(self, dt):
        self.timer += dt
        if self.timer >= self.cycle_time:
            self.timer = 0
            # Toggle direction
            self.green_direction = 'vertical' if self.green_direction == 'horizontal' else 'horizontal'
    
    def is_green_for(self, road):
        """Check if light is green for a given road entering this intersection"""
        if not road:
            return True
        # Determine if road is horizontal or vertical
        dx = abs(road.end_node.x - road.start_node.x)
        dy = abs(road.end_node.y - road.start_node.y)
        road_direction = 'horizontal' if dx > dy else 'vertical'
        return road_direction == self.green_direction

class Intersection:
    def __init__(self, id, x, y, zone='Mixed'):
        self.id = id
        self.x = x
        self.y = y
        self.zone = zone # 'Residential', 'Commercial', 'Industrial', 'Mixed'
        self.outgoing_roads = []
        self.incoming_roads = []
        self.traffic_light = None

    def __repr__(self):
        return f"Node({self.id}, {self.zone})"
    
    def __lt__(self, other):
        return self.id < other.id

class Road:
    def __init__(self, id, start_node, end_node, lanes=2, speed_limit=50, length_override=None):
        self.id = id
        self.start_node = start_node
        self.end_node = end_node
        self.lanes = lanes
        self.speed_limit = speed_limit # km/h
        # Allow override for non-grid roads
        if length_override:
            self.length = length_override
        else:
            self.length = math.sqrt((start_node.x - end_node.x)**2 + (start_node.y - end_node.y)**2)
        self.capacity = lanes * (self.length / 5) # 5 meters per car approx
        self.vehicles = deque()
        self.has_accident = False
        self.accident_timer = 0
        self.accident_duration = 0
        self.traffic_count = 0  # For heatmap
        
    def get_flow_speed(self, weather_multiplier=1.0):
        # Basic traffic flow model: speed decreases as density increases
        density = len(self.vehicles) / self.capacity if self.capacity > 0 else 1
        # V = V_free * (1 - density)
        speed = self.speed_limit * max(0.1, (1 - density))
        # Accident reduces speed by 10%
        if self.has_accident:
            speed *= 0.9
        # Weather reduces speed
        speed *= weather_multiplier
        return speed
    
    def get_travel_cost(self, weather_multiplier=1.0):
        # Cost = travel time, affected by traffic density
        speed = self.get_flow_speed(weather_multiplier)
        if speed > 0:
            travel_time = (self.length / 1000) / speed * 3600
        else:
            travel_time = float('inf')
        # Add penalty for congestion
        density = len(self.vehicles) / self.capacity if self.capacity > 0 else 0
        congestion_penalty = density * 10
        # Accident adds extra penalty
        if self.has_accident:
            congestion_penalty += 20
        return travel_time + congestion_penalty
    
    def update_traffic_count(self):
        # Accumulate traffic for heatmap
        self.traffic_count += len(self.vehicles)
        
    def decay_traffic_count(self, decay_factor=0.95):
        # Decay traffic count over time
        self.traffic_count *= decay_factor
    
    def trigger_accident(self, duration=10.0):
        """Trigger an accident on this road"""
        if not self.has_accident:
            self.has_accident = True
            self.accident_duration = duration
            self.accident_timer = 0
            return True
        return False
    
    def update_accident(self, dt):
        """Update accident state"""
        if self.has_accident:
            self.accident_timer += dt
            if self.accident_timer >= self.accident_duration:
                self.has_accident = False
                self.accident_timer = 0
                self.accident_duration = 0

    def __repr__(self):
        return f"Road({self.id}, {self.start_node.id}->{self.end_node.id})"

class Vehicle:
    def __init__(self, id, home_node, sim, start_time):
        self.id = id
        self.home_node = home_node  # Residential zone
        self.sim = sim
        self.current_node = home_node
        self.path = []  # List of Roads
        self.current_road_index = 0
        self.position_on_road = 0  # 0 to road.length
        self.start_time = start_time
        self.state = 'at_home'  # 'at_home', 'traveling_to_work', 'at_work', 'traveling_home'
        self.wait_timer = 0  # Time to wait at destination
        self.destination_node = None
        self.color = random.choice(VEHICLE_COLORS)  # Random car color
        self.trips_completed = 0
        self.total_travel_time = 0
        self.current_trip_start = 0

    def start_trip(self, destination_node):
        """Start a new trip to destination"""
        self.destination_node = destination_node
        path = self.sim.get_path(self.current_node, destination_node)
        if path:
            self.path = path
            self.current_road_index = 0
            self.position_on_road = 0
            path[0].vehicles.append(self)
            self.current_trip_start = self.sim.time
            return True
        return False

    def move(self, dt, speed_multiplier=1.0):
        if self.state in ['at_home', 'at_work']:
            # Waiting at location
            self.wait_timer -= dt
            return

        if not self.path or self.current_road_index >= len(self.path):
            return

        current_road = self.path[self.current_road_index]
        
        # Check traffic light at end of road
        end_intersection = current_road.end_node
        if end_intersection.traffic_light:
            # If near the end of the road, check if we can proceed
            distance_to_end = current_road.length - self.position_on_road
            if distance_to_end < 15:  # 15 pixels from intersection
                if not end_intersection.traffic_light.is_green_for(current_road):
                    # Stop at red light
                    return
        
        speed = current_road.get_flow_speed(self.sim.weather_multiplier)
        # Convert speed from km/h to pixels/s (assuming 1 pixel = 1 meter)
        # 50 km/h = 50,000 m / 3600 s = 13.88 m/s
        pixels_per_second = speed * 1000 / 3600 * speed_multiplier
        
        self.position_on_road += pixels_per_second * dt
        
        if self.position_on_road >= current_road.length:
            # Remove from current road
            if self in current_road.vehicles:
                current_road.vehicles.remove(self)
            
            self.current_road_index += 1
            self.position_on_road = 0
            
            if self.current_road_index >= len(self.path):
                # Arrived at destination
                self.current_node = self.destination_node
                self.path = []
                
                # Track trip time
                trip_time = self.sim.time - self.current_trip_start
                self.total_travel_time += trip_time
                self.trips_completed += 1
                
                if self.state == 'traveling_to_work':
                    self.state = 'at_work'
                    self.wait_timer = random.uniform(5, 15)  # Wait 5-15 seconds at work
                elif self.state == 'traveling_home':
                    self.state = 'at_home'
                    self.wait_timer = random.uniform(3, 10)  # Wait 3-10 seconds at home
            else:
                # Add to next road
                next_road = self.path[self.current_road_index]
                next_road.vehicles.append(self)

class CitySimulation:
    def __init__(self, seed=SEED):
        random.seed(seed)
        self.intersections = []
        self.roads = []
        self.vehicles = []
        self.time = 0
        self.vehicle_counter = 0
        self.speed_multiplier = 1.0  # For speed control
        self.total_accidents = 0
        self.weather_state = WEATHER_STATES[0][0]
        self.weather_multiplier = WEATHER_STATES[0][1]
        self.weather_timer = 0
        self.weather_change_interval = 60  # seconds
        self.tracked_vehicle_id = None
        
        self.generate_city()

    def generate_city(self):
        """Generate a more realistic city layout with varying road lengths"""
        # Create intersections with more organic placement
        node_id = 0
        
        # Define zone regions
        # Top area: Residential, Middle: Commercial, Bottom: Industrial
        
        # Create main intersections with some randomness in positions
        positions = []
        
        # Create a more organic grid with varying spacing
        base_spacing_x = 120
        base_spacing_y = 100
        
        rows = 6
        cols = 7
        
        for r in range(rows):
            for c in range(cols):
                # Base position with some randomness
                x = 80 + c * base_spacing_x + random.randint(-15, 15)
                y = 60 + r * base_spacing_y + random.randint(-10, 10)
                
                # Ensure within bounds
                x = max(50, min(WIDTH - 50, x))
                y = max(50, min(HEIGHT - 50, y))
                
                # Assign zones based on row
                if r < 2:
                    zone = 'Residential'
                elif r >= 4:
                    zone = 'Industrial'
                else:
                    zone = 'Commercial'
                
                node = Intersection(node_id, x, y, zone)
                self.intersections.append(node)
                positions.append((r, c, node))
                node_id += 1
        
        # Create a lookup grid
        grid = {}
        for r, c, node in positions:
            grid[(r, c)] = node
        
        # Create roads with varying lengths and properties
        road_id = 0
        for r in range(rows):
            for c in range(cols):
                if (r, c) not in grid:
                    continue
                current = grid[(r, c)]
                
                # Connect to right neighbor
                if (r, c + 1) in grid:
                    right = grid[(r, c + 1)]
                    # Vary lanes based on importance
                    lanes = random.choices([1, 2, 3], weights=[0.3, 0.5, 0.2])[0]
                    speed_limit = random.choice([40, 50, 60])
                    
                    r1 = Road(road_id, current, right, lanes=lanes, speed_limit=speed_limit)
                    r2 = Road(road_id + 1, right, current, lanes=lanes, speed_limit=speed_limit)
                    self.roads.extend([r1, r2])
                    current.outgoing_roads.append(r1)
                    right.incoming_roads.append(r1)
                    right.outgoing_roads.append(r2)
                    current.incoming_roads.append(r2)
                    road_id += 2
                
                # Connect to bottom neighbor
                if (r + 1, c) in grid:
                    down = grid[(r + 1, c)]
                    lanes = random.choices([1, 2, 3], weights=[0.3, 0.5, 0.2])[0]
                    speed_limit = random.choice([40, 50, 60])
                    
                    r1 = Road(road_id, current, down, lanes=lanes, speed_limit=speed_limit)
                    r2 = Road(road_id + 1, down, current, lanes=lanes, speed_limit=speed_limit)
                    self.roads.extend([r1, r2])
                    current.outgoing_roads.append(r1)
                    down.incoming_roads.append(r1)
                    down.outgoing_roads.append(r2)
                    current.incoming_roads.append(r2)
                    road_id += 2
        
        # Add some diagonal roads for more interesting paths
        for r in range(rows - 1):
            for c in range(cols - 1):
                if (r, c) in grid and (r + 1, c + 1) in grid:
                    if random.random() < 0.3:  # 30% chance of diagonal
                        current = grid[(r, c)]
                        diag = grid[(r + 1, c + 1)]
                        
                        lanes = 1
                        speed_limit = 40
                        # Calculate actual length for diagonal
                        diag_length = math.sqrt(2) * base_spacing_x * 1.2
                        
                        r1 = Road(road_id, current, diag, lanes=lanes, speed_limit=speed_limit)
                        r2 = Road(road_id + 1, diag, current, lanes=lanes, speed_limit=speed_limit)
                        self.roads.extend([r1, r2])
                        current.outgoing_roads.append(r1)
                        diag.incoming_roads.append(r1)
                        diag.outgoing_roads.append(r2)
                        current.incoming_roads.append(r2)
                        road_id += 2
        
        # Add traffic lights to intersections with multiple incoming roads
        for node in self.intersections:
            if len(node.incoming_roads) >= 2:
                node.traffic_light = TrafficLight(node, cycle_time=random.uniform(4, 8))

    def get_path(self, start_node, end_node):
        # Dijkstra to find shortest path based on travel time (including traffic density)
        counter = 0
        queue = [(0, counter, start_node, [])]
        visited = set()
        
        while queue:
            (cost, _, current_node, path) = heapq.heappop(queue)
            if current_node in visited:
                continue
            visited.add(current_node)
            
            if current_node == end_node:
                return path
            
            for road in current_node.outgoing_roads:
                if road.end_node not in visited:
                    counter += 1
                    new_cost = cost + road.get_travel_cost(self.weather_multiplier)
                    heapq.heappush(queue, (new_cost, counter, road.end_node, path + [road]))
        return None

    def update_weather(self, dt):
        self.weather_timer += dt
        if self.weather_timer >= self.weather_change_interval:
            self.weather_timer = 0
            self.weather_state, self.weather_multiplier = random.choice(WEATHER_STATES)

    def spawn_vehicle(self):
        # Spawn a new vehicle with a home in residential zone
        residential_nodes = [n for n in self.intersections if n.zone == 'Residential']
        
        if not residential_nodes:
            return

        home = random.choice(residential_nodes)
        vehicle = Vehicle(self.vehicle_counter, home, self, self.time)
        self.vehicles.append(vehicle)
        self.vehicle_counter += 1

    def trigger_random_accident(self, dt):
        """Randomly trigger an accident on a road"""
        # Scale accident probability by dt for consistent rate
        accident_rate_per_second = 0.002
        if random.random() < accident_rate_per_second * dt:
            # Pick a random road with vehicles
            roads_with_traffic = [r for r in self.roads if len(r.vehicles) > 0 and not r.has_accident]
            if roads_with_traffic:
                road = random.choice(roads_with_traffic)
                duration = random.uniform(8, 20)  # 8-20 seconds
                if road.trigger_accident(duration):
                    self.total_accidents += 1

    def update(self, dt):
        dt_scaled = dt * self.speed_multiplier
        self.time += dt_scaled
        
        # Update weather
        self.update_weather(dt_scaled)
        
        # Update traffic lights
        for node in self.intersections:
            if node.traffic_light:
                node.traffic_light.update(dt_scaled)
        
        # Update road accidents and traffic counts
        for road in self.roads:
            road.update_accident(dt_scaled)
            road.update_traffic_count()
            road.decay_traffic_count()
        
        # Random accidents
        self.trigger_random_accident(dt_scaled)
        
        # Spawn new vehicles periodically
        if random.random() < 0.08 * self.speed_multiplier:
            if len(self.vehicles) < 80:
                self.spawn_vehicle()
            
        # Update vehicles
        for v in self.vehicles:
            # Check if vehicle needs to start a new trip
            if v.state == 'at_home' and v.wait_timer <= 0:
                # Go to work or fun
                dest_nodes = [n for n in self.intersections if n.zone in ['Industrial', 'Commercial']]
                if dest_nodes:
                    dest = random.choice(dest_nodes)
                    if v.start_trip(dest):
                        v.state = 'traveling_to_work'
            elif v.state == 'at_work' and v.wait_timer <= 0:
                # Go back home
                if v.start_trip(v.home_node):
                    v.state = 'traveling_home'
            
            v.move(dt_scaled, self.speed_multiplier)
    
    def get_stats(self):
        """Get simulation statistics"""
        traveling = sum(1 for v in self.vehicles if v.state in ['traveling_to_work', 'traveling_home'])
        at_home = sum(1 for v in self.vehicles if v.state == 'at_home')
        at_work = sum(1 for v in self.vehicles if v.state == 'at_work')
        
        # Congested roads (density > 0.5)
        congested = sum(1 for r in self.roads if r.capacity > 0 and len(r.vehicles) / r.capacity > 0.5)
        
        # Active accidents
        active_accidents = sum(1 for r in self.roads if r.has_accident)
        
        # Average trip time
        total_trips = sum(v.trips_completed for v in self.vehicles)
        total_time = sum(v.total_travel_time for v in self.vehicles)
        avg_trip_time = total_time / total_trips if total_trips > 0 else 0
        
        return {
            'total_vehicles': len(self.vehicles),
            'traveling': traveling,
            'at_home': at_home,
            'at_work': at_work,
            'congested_roads': congested,
            'active_accidents': active_accidents,
            'total_accidents': self.total_accidents,
            'avg_trip_time': avg_trip_time,
            'total_trips': total_trips,
            'weather_state': self.weather_state,
            'weather_multiplier': self.weather_multiplier
        }

    def get_vehicle_by_id(self, vehicle_id):
        for v in self.vehicles:
            if v.id == vehicle_id:
                return v
        return None

class CityGUI:
    def __init__(self, root, sim):
        self.root = root
        self.sim = sim
        
        # Main frame
        self.main_frame = tk.Frame(root)
        self.main_frame.pack(fill=tk.BOTH, expand=True)
        
        # Canvas for city visualization
        self.canvas = tk.Canvas(self.main_frame, width=WIDTH, height=HEIGHT, bg='#1a1a2e')
        self.canvas.pack(side=tk.LEFT, padx=5, pady=5)
        
        # Right panel for controls and stats
        self.right_panel = tk.Frame(self.main_frame, width=200)
        self.right_panel.pack(side=tk.RIGHT, fill=tk.Y, padx=5, pady=5)
        self.right_panel.pack_propagate(False)
        
        # Speed control
        speed_frame = tk.LabelFrame(self.right_panel, text="Speed Control", font=('Arial', 10, 'bold'))
        speed_frame.pack(fill=tk.X, padx=5, pady=5)
        
        self.speed_var = tk.DoubleVar(value=1.0)
        self.speed_label = tk.Label(speed_frame, text="1.0x", font=('Arial', 12))
        self.speed_label.pack()
        
        self.speed_slider = ttk.Scale(speed_frame, from_=0.1, to=5.0, variable=self.speed_var, 
                                       orient=tk.HORIZONTAL, command=self.update_speed)
        self.speed_slider.pack(fill=tk.X, padx=5, pady=5)
        
        # Speed buttons
        btn_frame = tk.Frame(speed_frame)
        btn_frame.pack(fill=tk.X, padx=5)
        tk.Button(btn_frame, text="0.5x", command=lambda: self.set_speed(0.5), width=5).pack(side=tk.LEFT, padx=2)
        tk.Button(btn_frame, text="1x", command=lambda: self.set_speed(1.0), width=5).pack(side=tk.LEFT, padx=2)
        tk.Button(btn_frame, text="2x", command=lambda: self.set_speed(2.0), width=5).pack(side=tk.LEFT, padx=2)
        tk.Button(btn_frame, text="5x", command=lambda: self.set_speed(5.0), width=5).pack(side=tk.LEFT, padx=2)
        
        # Heatmap toggle
        heatmap_frame = tk.LabelFrame(self.right_panel, text="Display", font=('Arial', 10, 'bold'))
        heatmap_frame.pack(fill=tk.X, padx=5, pady=5)
        
        self.show_heatmap = tk.BooleanVar(value=False)
        tk.Checkbutton(heatmap_frame, text="Show Heatmap", variable=self.show_heatmap, 
                       command=self.draw).pack(anchor='w', padx=5)
        
        # Vehicle tracking
        track_frame = tk.LabelFrame(self.right_panel, text="Track Vehicle", font=('Arial', 10, 'bold'))
        track_frame.pack(fill=tk.X, padx=5, pady=5)
        
        tk.Label(track_frame, text="Vehicle ID:").pack(anchor='w', padx=5)
        self.track_entry = tk.Entry(track_frame)
        self.track_entry.pack(fill=tk.X, padx=5, pady=2)
        
        track_btn_frame = tk.Frame(track_frame)
        track_btn_frame.pack(fill=tk.X, padx=5, pady=2)
        tk.Button(track_btn_frame, text="Track", command=self.track_vehicle).pack(side=tk.LEFT, padx=2)
        tk.Button(track_btn_frame, text="Clear", command=self.clear_tracking).pack(side=tk.LEFT, padx=2)
        
        self.track_status = tk.Label(track_frame, text="None", fg='gray', font=('Arial', 8))
        self.track_status.pack(anchor='w', padx=5)
        
        # Stats panel
        stats_frame = tk.LabelFrame(self.right_panel, text="Live Statistics", font=('Arial', 10, 'bold'))
        stats_frame.pack(fill=tk.X, padx=5, pady=5)
        
        self.stats_text = tk.Text(stats_frame, height=12, width=25, font=('Courier', 9), bg='#2d2d44', fg='white')
        self.stats_text.pack(fill=tk.X, padx=5, pady=5)
        self.stats_text.config(state=tk.DISABLED)
        
        # Legend
        legend_frame = tk.LabelFrame(self.right_panel, text="Legend", font=('Arial', 10, 'bold'))
        legend_frame.pack(fill=tk.X, padx=5, pady=5)
        
        legends = [
            ("● Residential", '#3498db'),
            ("● Commercial", '#27ae60'),
            ("● Industrial", '#e67e22'),
            ("— Low Traffic", '#2ecc71'),
            ("— High Traffic", '#e74c3c'),
            ("⚠ Accident", '#ff0000'),
            ("● Green Light", '#00ff00'),
            ("● Red Light", '#ff0000'),
            ("■ Heatmap", '#00bcd4'),
            ("★ Tracked Path", '#ffff00'),
        ]
        
        for text, color in legends:
            tk.Label(legend_frame, text=text, fg=color, font=('Arial', 9), anchor='w').pack(fill=tk.X, padx=5)
        
        # Info label at bottom
        self.info_frame = tk.Frame(root)
        self.info_frame.pack(fill=tk.X, padx=5, pady=2)
        
        self.info_label = tk.Label(self.info_frame, text="City Traffic Simulation", font=('Arial', 11, 'bold'))
        self.info_label.pack(side=tk.LEFT)
        
        self.time_label = tk.Label(self.info_frame, text="", font=('Arial', 10))
        self.time_label.pack(side=tk.RIGHT)
        
        self.last_update = time.time()
        self.animate()

    def update_speed(self, val):
        speed = float(val)
        self.sim.speed_multiplier = speed
        self.speed_label.config(text=f"{speed:.1f}x")
    
    def set_speed(self, speed):
        self.speed_var.set(speed)
        self.update_speed(speed)

    def animate(self):
        now = time.time()
        dt = now - self.last_update
        self.last_update = now
        
        # Cap dt to avoid huge jumps
        dt = min(dt, 0.1)
        
        self.sim.update(dt)
        self.draw()
        self.update_stats_display()
        
        self.root.after(int(1000/FPS), self.animate)

    def update_stats_display(self):
        stats = self.sim.get_stats()
        
        self.stats_text.config(state=tk.NORMAL)
        self.stats_text.delete(1.0, tk.END)
        
        text = f"""Time: {int(self.sim.time)}s
Seed: {SEED}
Speed: {self.sim.speed_multiplier:.1f}x
Weather: {stats['weather_state']} ({stats['weather_multiplier']:.0%})

--- Vehicles ---
Total: {stats['total_vehicles']}
Traveling: {stats['traveling']}
At Home: {stats['at_home']}
At Work: {stats['at_work']}

--- Traffic ---
Congested Roads: {stats['congested_roads']}

--- Accidents ---
Active: {stats['active_accidents']}
Total: {stats['total_accidents']}

--- Trips ---
Completed: {stats['total_trips']}
Avg Time: {stats['avg_trip_time']:.1f}s
"""
        self.stats_text.insert(tk.END, text)
        self.stats_text.config(state=tk.DISABLED)
        
        self.time_label.config(text=f"Simulation Time: {int(self.sim.time)}s | Weather: {stats['weather_state']}")

    def draw(self):
        self.canvas.delete("all")
        
        # Draw roads first (underneath)
        for road in self.sim.roads:
            self.draw_road(road)

        # Draw heatmap overlay if enabled
        if self.show_heatmap.get():
            self.draw_heatmap()

        # Draw intersections
        for node in self.sim.intersections:
            self.draw_intersection(node)

        # Draw vehicles
        for v in self.sim.vehicles:
            self.draw_vehicle(v)
        
        # Draw tracked vehicle path
        if self.sim.tracked_vehicle_id is not None:
            self.draw_tracked_path()

    def draw_road(self, road):
        """Draw a road with congestion coloring"""
        # Color based on congestion
        density = len(road.vehicles) / road.capacity if road.capacity > 0 else 0
        color = self.get_congestion_color(density)
        
        # Calculate road direction
        dx = road.end_node.x - road.start_node.x
        dy = road.end_node.y - road.start_node.y
        dist = math.sqrt(dx*dx + dy*dy)
        if dist == 0:
            return
        
        # Perpendicular offset for visual separation of bidirectional roads
        offset_x = -dy/dist * 3
        offset_y = dx/dist * 3
        
        # Road line width based on lanes
        line_width = max(2, road.lanes * 2 + 1)
        
        # Draw road
        self.canvas.create_line(
            road.start_node.x + offset_x, road.start_node.y + offset_y,
            road.end_node.x + offset_x, road.end_node.y + offset_y,
            fill=color, width=line_width, capstyle=tk.ROUND
        )
        
        # Draw accident warning if applicable
        if road.has_accident:
            mid_x = (road.start_node.x + road.end_node.x) / 2 + offset_x
            mid_y = (road.start_node.y + road.end_node.y) / 2 + offset_y
            
            # Warning triangle
            size = 8
            points = [
                mid_x, mid_y - size,
                mid_x - size, mid_y + size,
                mid_x + size, mid_y + size
            ]
            self.canvas.create_polygon(points, fill='#ff0000', outline='#ffff00', width=2)
            
            # Exclamation mark
            self.canvas.create_text(mid_x, mid_y, text="!", fill='white', font=('Arial', 8, 'bold'))

    def draw_intersection(self, node):
        """Draw an intersection with zone color and traffic light"""
        # Zone color
        color = '#7f8c8d'  # Gray for mixed
        if node.zone == 'Residential':
            color = '#3498db'  # Blue
        elif node.zone == 'Industrial':
            color = '#e67e22'  # Orange
        elif node.zone == 'Commercial':
            color = '#27ae60'  # Green
        
        radius = 10
        self.canvas.create_oval(
            node.x - radius, node.y - radius,
            node.x + radius, node.y + radius,
            fill=color, outline='white', width=2
        )
        
        # Draw traffic light indicator if present
        if node.traffic_light:
            # Draw small traffic light indicators
            light_radius = 4
            offset = 15
            
            # Horizontal light (for horizontal roads)
            h_color = '#00ff00' if node.traffic_light.green_direction == 'horizontal' else '#ff0000'
            self.canvas.create_oval(
                node.x + offset - light_radius, node.y - light_radius,
                node.x + offset + light_radius, node.y + light_radius,
                fill=h_color, outline='white'
            )
            
            # Vertical light (for vertical roads)
            v_color = '#00ff00' if node.traffic_light.green_direction == 'vertical' else '#ff0000'
            self.canvas.create_oval(
                node.x - light_radius, node.y - offset - light_radius,
                node.x + light_radius, node.y - offset + light_radius,
                fill=v_color, outline='white'
            )

    def draw_vehicle(self, v):
        """Draw a vehicle with its color"""
        # Only draw vehicles that are traveling
        if v.state not in ['traveling_to_work', 'traveling_home']:
            return
        if not v.path or v.current_road_index >= len(v.path):
            return
        
        road = v.path[v.current_road_index]
        
        # Calculate actual position
        ratio = min(1.0, v.position_on_road / road.length) if road.length > 0 else 0
        x = road.start_node.x + (road.end_node.x - road.start_node.x) * ratio
        y = road.start_node.y + (road.end_node.y - road.start_node.y) * ratio
        
        # Offset vehicle to stay on its side of the road
        dx = road.end_node.x - road.start_node.x
        dy = road.end_node.y - road.start_node.y
        dist = math.sqrt(dx*dx + dy*dy)
        if dist > 0:
            offset_x = -dy/dist * 3
            offset_y = dx/dist * 3
            x += offset_x
            y += offset_y
        
        radius = 3
        # Highlight tracked vehicle
        outline_color = 'white'
        outline_width = 1
        if self.sim.tracked_vehicle_id == v.id:
            outline_color = '#ffff00'
            outline_width = 2
            radius = 4
        
        self.canvas.create_oval(
            x - radius, y - radius,
            x + radius, y + radius,
            fill=v.color, outline=outline_color, width=outline_width
        )

    def draw_heatmap(self):
        """Draw heatmap overlay showing traffic density"""
        # Find max traffic count for normalization
        max_traffic = max((road.traffic_count for road in self.sim.roads), default=1)
        
        for road in self.sim.roads:
            if road.traffic_count <= 0:
                continue
            
            # Calculate heat intensity
            intensity = min(1.0, road.traffic_count / max_traffic)
            
            # Heatmap color (blue to red)
            r = int(255 * intensity)
            g = int(50 * (1 - intensity))
            b = int(255 * (1 - intensity))
            heat_color = f'#{r:02x}{g:02x}{b:02x}'
            
            # Calculate road direction
            dx = road.end_node.x - road.start_node.x
            dy = road.end_node.y - road.start_node.y
            dist = math.sqrt(dx*dx + dy*dy)
            if dist == 0:
                continue
            
            # Draw heatmap overlay
            self.canvas.create_line(
                road.start_node.x, road.start_node.y,
                road.end_node.x, road.end_node.y,
                fill=heat_color, width=6, capstyle=tk.ROUND, stipple='gray50'
            )

    def draw_tracked_path(self):
        """Draw the path of the tracked vehicle"""
        vehicle = self.sim.get_vehicle_by_id(self.sim.tracked_vehicle_id)
        if not vehicle or not vehicle.path:
            return
        
        # Draw path as dashed yellow line
        for road in vehicle.path:
            self.canvas.create_line(
                road.start_node.x, road.start_node.y,
                road.end_node.x, road.end_node.y,
                fill='#ffff00', width=3, dash=(5, 3)
            )

    def track_vehicle(self):
        """Set vehicle tracking based on entry"""
        try:
            vehicle_id = int(self.track_entry.get())
            vehicle = self.sim.get_vehicle_by_id(vehicle_id)
            if vehicle:
                self.sim.tracked_vehicle_id = vehicle_id
                self.track_status.config(text=f"Tracking {vehicle_id}", fg='green')
            else:
                self.track_status.config(text=f"Not Found", fg='red')
        except ValueError:
            self.track_status.config(text="Invalid ID", fg='red')

    def clear_tracking(self):
        self.sim.tracked_vehicle_id = None
        self.track_status.config(text="None", fg='gray')

    def get_congestion_color(self, density):
        """Get color based on traffic density"""
        density = min(1.0, density)  # Clamp to [0, 1]
        
        if density < 0.3:
            # Green (low density)
            return '#2ecc71'
        elif density < 0.6:
            # Yellow (medium density)
            return '#f1c40f'
        else:
            # Red (high density)
            return '#e74c3c'

if __name__ == "__main__":
    root = tk.Tk()
    root.title("City Traffic Simulation")
    sim = CitySimulation()
    gui = CityGUI(root, sim)
    root.mainloop()
