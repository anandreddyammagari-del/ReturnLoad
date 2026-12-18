import csv, random
from pathlib import Path
from datetime import datetime, timedelta

random.seed(42)
cities=[("Hyderabad",17.385,78.4867),("Vijayawada",16.5062,80.648),("Warangal",17.9689,79.5941),("Suryapet",17.1405,79.6236),("Nandigama",16.7715,80.285),("Visakhapatnam",17.6868,83.2185),("Chennai",13.0827,80.2707),("Bengaluru",12.9716,77.5946),("Mumbai",19.076,72.8777),("Pune",18.5204,73.8567),("Nagpur",21.1458,79.0882),("Delhi",28.6139,77.209),("Kolkata",22.5726,88.3639)]
def generate(out=None, vehicles=100, shipments=500, seed=42):
    random.seed(seed); out=Path(out or Path(__file__).resolve().parents[2]/"datasets"/"synthetic"); out.mkdir(parents=True,exist_ok=True)
    start=datetime(2024,1,1)
    with (out/"shipments.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.writer(f); w.writerow(["id","pickup_city","delivery_city","weight_tonnes","volume_m3","price_inr","created_at","cargo_type"])
        for i in range(shipments):
            a,b=random.sample(cities,2); wt=round(random.uniform(0.5,12),2); w.writerow([f"S{i+1:05}",a[0],b[0],wt,round(wt*random.uniform(1.8,3.8),2),round(random.uniform(2500,35000),-2),(start+timedelta(days=random.randrange(730))).date(),random.choice(["general","food","textiles","industrial"])])
    with (out/"vehicles.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.writer(f); w.writerow(["id","vehicle_type","capacity_tonnes","capacity_m3","mileage_kmpl"])
        for i in range(vehicles): w.writerow([f"V{i+1:04}",random.choice(["container_truck","rigid_truck","refrigerated"]),random.choice([5,10,15,20]),random.choice([20,35,55,70]),round(random.uniform(3,5),1)])
    return out
if __name__ == "__main__": print(generate())
