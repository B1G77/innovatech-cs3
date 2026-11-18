#!/usr/bin/env python3
"""Writes the CS3 diagrams as draw.io files that use the official AWS architecture icons
(draw.io's mxgraph.aws4 library). Open them in draw.io to edit; export to PNG with
    /Applications/draw.io.app/Contents/MacOS/draw.io -x -f png -s 2 -o <file>.png <file>.drawio
Usage: python3 scripts/docs/aws_diagrams.py   (writes docs/diagrams/network-aws.drawio)
"""
from pathlib import Path
from xml.sax.saxutils import quoteattr

OUT = Path(__file__).resolve().parents[2] / "docs/diagrams"
NET, COMP, DB, INTEG, SEC, STOR, GEN = "#8C4FFF", "#ED7100", "#C925D1", "#E7157B", "#DD344C", "#7AA116", "#232F3E"
BASE = "html=1;whiteSpace=wrap;fontFamily=Helvetica;"
GROUP = BASE + ("points=[];outlineConnect=0;gradientColor=none;fontSize=12;fontStyle=1;container=0;pointerEvents=0;"
                "collapsible=0;recursiveResize=0;shape=mxgraph.aws4.group;verticalAlign=top;align=left;spacingLeft=30;")
GROUPS = {
    "cloud": "grIcon=mxgraph.aws4.group_aws_cloud_alt;strokeColor=#232F3E;fillColor=none;fontColor=#232F3E;dashed=0;",
    "region": "grIcon=mxgraph.aws4.group_region;strokeColor=#00A4A6;fillColor=none;fontColor=#147EBA;dashed=1;",
    "vpc": "grIcon=mxgraph.aws4.group_vpc;strokeColor=#8C4FFF;fillColor=none;fontColor=#8C4FFF;dashed=0;",
    "public": "grIcon=mxgraph.aws4.group_security_group;grStroke=0;strokeColor=#7AA116;fillColor=#F2F6E8;fontColor=#248814;dashed=0;",
    "private": "grIcon=mxgraph.aws4.group_security_group;grStroke=0;strokeColor=#00A4A6;fillColor=#E6F6F7;fontColor=#147EBA;dashed=0;",
    "onprem": "grIcon=mxgraph.aws4.group_corporate_data_center;strokeColor=#7D8998;fillColor=none;fontColor=#5A6C86;dashed=0;",
}
PLAIN = {
    "az": BASE + "fillColor=none;strokeColor=#147EBA;dashed=1;verticalAlign=top;fontStyle=1;fontColor=#147EBA;fontSize=12;align=left;spacingLeft=8;",
    "sg": BASE + "fillColor=none;strokeColor=#DD3522;dashed=1;dashPattern=4 3;verticalAlign=bottom;align=left;spacingLeft=6;fontColor=#DD3522;fontSize=10;",
    "vlan": BASE + "fillColor=#F4F5F7;strokeColor=#7D8998;verticalAlign=top;align=left;spacingLeft=8;fontColor=#5A6C86;fontStyle=1;fontSize=11;rounded=0;",
    "note": BASE + "fillColor=#FFFFFF;strokeColor=#AAB7B8;align=left;verticalAlign=top;spacing=8;fontSize=11;fontColor=#232F3E;",
    "text": BASE + "text;strokeColor=none;fillColor=none;align=left;verticalAlign=middle;fontSize=11;fontColor=#232F3E;",
    "title": BASE + "text;strokeColor=none;fillColor=none;align=left;verticalAlign=middle;fontSize=18;fontStyle=1;fontColor=#232F3E;",
}
LABEL = "verticalLabelPosition=bottom;verticalAlign=top;align=center;fontSize=10;fontColor=#232F3E;aspect=fixed;dashed=0;whiteSpace=nowrap;"
SIDE = {"right": "labelPosition=right;verticalLabelPosition=middle;align=left;verticalAlign=middle;spacingLeft=4;",
        "left": "labelPosition=left;verticalLabelPosition=middle;align=right;verticalAlign=middle;spacingRight=4;"}


class Diagram:
    def __init__(self, name):
        self.name, self.cells = name, []

    def add(self, cid, value, style, x=0, y=0, w=0, h=0, edge=None):
        if edge:
            src, tgt, pts = edge
            waypoints = "".join(f'<mxPoint x="{px}" y="{py}"/>' for px, py in pts)
            self.cells.append(
                f'<mxCell id="{cid}" value={quoteattr(value)} style={quoteattr(style)} edge="1" parent="1" source="{src}" target="{tgt}">'
                f'<mxGeometry relative="1" as="geometry"><Array as="points">{waypoints}</Array></mxGeometry></mxCell>')
        else:
            self.cells.append(
                f'<mxCell id="{cid}" value={quoteattr(value)} style={quoteattr(style)} vertex="1" parent="1">'
                f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')

    def group(self, cid, label, kind, x, y, w, h):
        self.add(cid, label, GROUP + GROUPS[kind], x, y, w, h)

    def plain(self, cid, label, kind, x, y, w, h):
        self.add(cid, label, PLAIN[kind], x, y, w, h)

    def icon(self, cid, label, name, color, x, y, service=False, size=48, side=None):
        if service:  # a service icon: the coloured square with the white symbol
            style = BASE + LABEL + f"fillColor={color};strokeColor=#ffffff;shape=mxgraph.aws4.resourceIcon;resIcon=mxgraph.aws4.{name};"
        else:  # a resource icon: the symbol alone, in the category colour
            style = BASE + LABEL + f"fillColor={color};strokeColor=none;pointerEvents=1;shape=mxgraph.aws4.{name};"
        if side:
            style += SIDE[side] + "labelBackgroundColor=#FFFFFF;"
        self.add(cid, label, style.replace("html=1;whiteSpace=wrap;", "html=1;"), x, y, size, size)

    def tag(self, cid, text, x, y, color="#232F3E", w=160):
        """A flow label placed by hand, so it never sits on top of a line or an icon."""
        self.add(cid, text, BASE + f"text;strokeColor=none;fillColor=none;align=left;verticalAlign=middle;fontSize=10;"
                 f"fontStyle=1;fontColor={color};whiteSpace=nowrap;", x, y, w, 16)

    def link(self, cid, src, tgt, label="", color="#545B64", dashed=False, pts=(), both=False, width=1.5, exit=None, entry=None):
        port = (f"exitX={exit[0]};exitY={exit[1]};exitDx=0;exitDy=0;" if exit else "") + \
               (f"entryX={entry[0]};entryY={entry[1]};entryDx=0;entryDy=0;" if entry else "")
        style = (BASE + port + f"edgeStyle=orthogonalEdgeStyle;rounded=0;endArrow=block;endFill=1;strokeColor={color};"
                 f"strokeWidth={width};fontSize=10;fontColor={color};labelBackgroundColor=#FFFFFF;"
                 + ("dashed=1;" if dashed else "") + ("startArrow=block;startFill=1;" if both else ""))
        self.add(cid, label, style, edge=(src, tgt, pts))

    def write(self, path):
        body = "".join(self.cells)
        xml = (f'<mxfile host="drawio"><diagram name={quoteattr(self.name)} id="{path.stem}">'
               '<mxGraphModel grid="1" gridSize="10" page="0" pageScale="1" math="0" shadow="0">'
               f'<root><mxCell id="0"/><mxCell id="1" parent="0"/>{body}</root></mxGraphModel></diagram></mxfile>\n')
        path.write_text(xml)
        print("wrote", path)


def network():
    d = Diagram("CS3 network design")
    d.plain("title", "Innovatech CS3 · network design (draft, 18 November 2026)", "title", 20, 0, 700, 30)
    d.icon("users", "HR staff and employees<br>browser, anywhere", "users", GEN, 300, 40, side="right")

    # ---------------- AWS ----------------
    d.group("cloud", "AWS Cloud", "cloud", 20, 140, 1080, 1015)
    d.icon("cf", "Amazon CloudFront<br>HTTPS, *.cloudfront.net certificate", "cloudfront", NET, 300, 170, service=True, side="right")
    d.group("region", "Region eu-central-1 (Frankfurt)", "region", 40, 250, 1040, 885)
    d.group("vpc", "VPC innovatech-cs3 · 10.50.0.0/16", "vpc", 60, 300, 780, 625)
    d.icon("igw", "Internet gateway", "internet_gateway", NET, 426, 276, side="right")
    d.plain("aza", "Availability zone a", "az", 80, 350, 360, 560)
    d.plain("azb", "Availability zone b", "az", 460, 350, 360, 560)

    d.group("puba", "Public subnet 10.50.0.0/24", "public", 95, 380, 330, 120)
    d.icon("nat", "NAT gateway<br>only way out", "nat_gateway", NET, 360, 418, side="left")
    d.group("pubb", "Public subnet 10.50.1.0/24", "public", 475, 380, 330, 120)
    d.icon("alb", "Application Load Balancer<br>(nodes in both public subnets)", "application_load_balancer", NET, 700, 418, side="left")

    d.group("appa", "Private app subnet 10.50.10.0/24", "private", 95, 520, 330, 175)
    d.icon("srv", "k3s server<br>10.50.10.10<br>t3.small, control plane", "t3_instance", COMP, 140, 565)
    d.icon("ag1", "k3s agent 1<br>t3.medium<br>workloads", "t3_instance", COMP, 300, 565)
    d.group("appb", "Private app subnet 10.50.11.0/24", "private", 475, 520, 330, 175)
    d.icon("ag2", "k3s agent 2<br>t3.medium<br>workloads", "t3_instance", COMP, 700, 565)
    d.plain("sgn1", "sg nodes", "sg", 110, 552, 300, 132)
    d.plain("sgn2", "sg nodes", "sg", 490, 552, 300, 132)

    d.group("dba", "Private data subnet 10.50.20.0/24", "private", 95, 715, 330, 180)
    d.icon("rds", "RDS PostgreSQL (gp2)<br>databases hr, keycloak<br>encrypted", "rds_postgresql_instance", DB, 226, 760)
    d.plain("sgd", "sg db: 5432 from sg nodes only", "sg", 110, 748, 300, 135)
    d.group("dbb", "Private data subnet 10.50.21.0/24", "private", 475, 715, 330, 180)
    d.icon("standby", "RDS standby<br>Multi-AZ, failover test only", "db_instance_standby", DB, 612, 760)

    d.icon("vgw", "Virtual private<br>gateway", "vpn_gateway", NET, 816, 560)
    d.icon("vpn", "Site-to-Site VPN<br>2 IPsec tunnels, BGP", "site_to_site_vpn", NET, 935, 560)

    d.plain("svc", "Regional services (outside the VPC, reached over HTTPS)", "vlan", 60, 945, 1000, 170)
    services = [("sfn", "Step Functions<br>workflows", "step_functions", INTEG),
                ("lambda", "Lambda<br>workflow steps", "lambda", COMP),
                ("ssm", "Systems<br>Manager", "systems_manager", INTEG),
                ("secrets", "Secrets<br>Manager", "secrets_manager", SEC),
                ("iam", "IAM<br>roles", "identity_and_access_management", SEC),
                ("cw", "CloudWatch<br>logs, alarms", "cloudwatch_2", INTEG),
                ("trail", "CloudTrail<br>API audit", "cloudtrail", INTEG),
                ("sns", "SNS<br>e-mail to HR", "sns", INTEG),
                ("s3", "S3<br>state, archive", "s3", STOR),
                ("budget", "Budgets, Cost<br>Explorer", "budgets", STOR)]
    for i, (cid, label, name, color) in enumerate(services):
        d.icon(cid, label, name, color, 90 + i * 97, 985, service=True)

    # ---------------- Fontys netlab ----------------
    d.group("lab", "Fontys netlab vSphere · the office", "onprem", 1130, 300, 450, 835)
    d.icon("fnat", "Fontys NAT<br>145.220.75.5", "router", NET, 1331, 340, side="right")
    d.icon("fw01", "fw01 · office firewall<br>192.168.121.10 · IPsec + BGP (AS 65010)<br>nftables, quarantine set",
           "customer_gateway", NET, 1331, 470, side="right")
    vlan = BASE + "fillColor=#F4F5F7;strokeColor=#7D8998;verticalAlign=bottom;align=left;spacing=8;fontColor=#5A6C86;fontSize=10;"
    d.add("vlana", "<b style='font-size:11px'>PVlanA workstations · 10.10.10.0/24</b><br>Ubuntu Desktop 24.04, one VM per employee."
          "<br>Only inbound: RDP 3389 from Guacamole, over the VPN.", vlan, 1150, 600, 410, 190)
    d.icon("ws1", "ws-&lt;employee&gt;<br>role apps", "client", GEN, 1205, 640)
    d.icon("ws2", "ws-&lt;new employee&gt;<br>in quarantine", "client", GEN, 1405, 640)
    d.add("vlanb", "<b style='font-size:11px'>PVlanB servers · 10.10.20.0/24</b><br>ws01, ws02, srv01 from Case Study 2 stay as they are.",
          vlan, 1150, 810, 410, 170)
    d.icon("mgmt", "mgmt VM 10.10.20.20<br>runs Terraform", "traditional_server", GEN, 1205, 845)
    d.icon("vc", "vCenter<br>Ubuntu template", "traditional_server", GEN, 1405, 845)

    # ---------------- flows (labels are placed by hand with tag) ----------------
    ink = "#232F3E"
    d.link("e1", "users", "cf", color=ink)
    d.tag("t1", "1 HTTPS", 330, 112)
    d.link("e2", "cf", "alb", color=ink, exit=(0.5, 1), entry=(0.5, 0), pts=[(324, 262), (724, 262)])
    d.tag("t2", "1 HTTP :80, CloudFront prefix list only", 730, 318)
    d.link("e3", "alb", "ag2", color=ink)
    d.tag("t3", "1 Traefik NodePort", 730, 503)
    d.link("e4", "ag1", "rds", color=DB, exit=(1, 0.5), entry=(1, 0.5), pts=[(390, 589), (390, 784)])
    d.tag("t4", "2 :5432", 395, 700, color=DB, w=60)
    d.link("e5", "nat", "igw", color=NET, dashed=True, exit=(0.5, 0), pts=[(384, 335), (450, 335)])
    d.tag("t5", "5 egress", 390, 357, color=NET, w=60)
    d.link("e7", "vgw", "vpn", color="#7B3FE4", both=True, width=2.5)
    d.link("e8", "vpn", "fw01", color="#7B3FE4", both=True, width=2.5, exit=(1, 0.5), entry=(0, 0.5), pts=[(1110, 584), (1110, 494)])
    d.link("e9", "fw01", "fnat", color="#7B3FE4", both=True, width=2.5)
    d.link("e10", "fw01", "ws1", color=ink, exit=(0.5, 1), entry=(0.5, 0), pts=[(1355, 575), (1229, 575)])
    d.tag("t10", "3 RDP 3389", 1240, 560)
    d.link("e11", "fw01", "ws2", color=SEC, dashed=True, exit=(0.5, 1), entry=(0.5, 0), pts=[(1355, 575), (1429, 575)])
    d.tag("t11", "SSM + updates only", 1436, 560, color=SEC)
    d.link("e12", "ssm", "mgmt", color=INTEG, dashed=True, exit=(1, 0.5), entry=(0, 0.5),
           pts=[(362, 1009), (362, 1088), (1110, 1088), (1110, 869)])
    d.tag("t12", "4 Run Command", 700, 1072, color=INTEG)

    d.plain("flows", "<b>Allowed traffic (everything else is denied)</b><br>"
            "1  Browser → CloudFront (HTTPS) → load balancer (port 80, CloudFront prefix list only) → k3s Traefik NodePort<br>"
            "2  k3s nodes → RDS 5432; inside the cluster only the paths each NetworkPolicy allows (portal → API → database, Keycloak → database)<br>"
            "3  Guacamole (namespace desktop) → ws-&lt;employee&gt; RDP 3389, through the VPN and fw01, only after the workstation passed its baseline<br>"
            "4  Systems Manager → mgmt VM (the VM connects out over HTTPS 443) · mgmt VM → vCenter 443<br>"
            "5  Cluster nodes → internet only through the NAT gateway; the data subnets have no internet route<br>"
            "No public IPs on nodes or database · no SSH: admin access through SSM · CS2 uses 10.30/16 and 10.40/16 on the same VPN, so CS3 uses 10.50/16",
            "note", 20, 1180, 1560, 130)
    d.write(OUT / "network-aws.drawio")


if __name__ == "__main__":
    network()
