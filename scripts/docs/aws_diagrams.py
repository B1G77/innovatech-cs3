#!/usr/bin/env python3
"""Writes the CS3 diagrams as draw.io files with the official AWS icons (draw.io's mxgraph.aws4
library), in a dark layered style: coloured layer frames with upper-case titles, every arrow
labelled with protocol and port, requirement IDs (P3-xx) next to each control.
    python3 scripts/docs/aws_diagrams.py        writes docs/diagrams/{network-aws,architecture}.drawio
    draw.io -x -f png -s 2 -b 20 -o <file>.png <file>.drawio
Flow labels are separate text cells placed by hand, so no label ever sits on a line or a border.
"""
from pathlib import Path
from xml.sax.saxutils import quoteattr

OUT = Path(__file__).resolve().parents[2] / "docs/diagrams"
BG, FG, MUTED = "#0E1117", "#E6EDF3", "#9DA7B3"
NET, COMP, DB, INTEG, SEC, STOR = "#A371F7", "#ED7100", "#D865E8", "#F778BA", "#F85149", "#7AA116"
WEB, VPN, OPS = "#58A6FF", "#A371F7", "#3FB950"
BASE = "html=1;whiteSpace=wrap;fontFamily=Helvetica;"
TEXT = BASE + "text;strokeColor=none;fillColor=none;verticalAlign=middle;"
AWSGROUP = BASE + ("points=[];outlineConnect=0;gradientColor=none;fontSize=13;fontStyle=1;container=0;pointerEvents=0;"
                   "collapsible=0;recursiveResize=0;shape=mxgraph.aws4.group;verticalAlign=top;align=left;spacingLeft=30;spacingTop=2;")
GROUPICON = {"cloud": "group_aws_cloud_alt", "region": "group_region", "vpc": "group_vpc",
             "subnet": "group_security_group", "onprem": "group_corporate_data_center"}


class Diagram:
    def __init__(self, name):
        self.name, self.cells, self.n = name, [], 0

    def _id(self):
        self.n += 1
        return f"c{self.n}"

    def add(self, value, style, x, y, w, h, cid=None):
        cid = cid or self._id()
        self.cells.append(f'<mxCell id="{cid}" value={quoteattr(value)} style={quoteattr(style)} vertex="1" parent="1">'
                          f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')
        return cid

    def text(self, html, x, y, w, h, size=11, color=FG, align="left", bold=False):
        return self.add(html, TEXT + f"align={align};fontSize={size};fontColor={color};" + ("fontStyle=1;" if bold else ""), x, y, w, h)

    def frame(self, title, x, y, w, h, color, dashed=False, fill="none", icon=None, at="top"):
        """A layer: AWS group shape when icon is given, else a rounded rectangle. The upper-case title sits
        top left; at="top-right" or "bottom" moves it out of the way of lines that cross the border."""
        if icon:
            style = AWSGROUP + f"grIcon=mxgraph.aws4.{GROUPICON[icon]};strokeColor={color};fillColor={fill};fontColor={color};"
        else:
            style = BASE + (f"rounded=1;arcSize=2;absoluteArcSize=1;strokeColor={color};fillColor={fill};fontColor={color};"
                            "verticalAlign=top;align=left;spacingLeft=12;spacingTop=4;fontSize=13;fontStyle=1;")
        place = {"top": "", "top-right": "align=right;spacingRight=12;", "bottom": "verticalAlign=bottom;spacingBottom=6;"}[at]
        return self.add(title.upper(), style + place + ("dashed=1;dashPattern=6 4;" if dashed else "") + "strokeWidth=1.5;", x, y, w, h)

    def box(self, title, sub, x, y, w, h, color, cid=None, icon=None, service=True, fill="#161B22"):
        """A component: bold title, muted detail lines; with icon, an AWS icon sits left of the text."""
        label = f"<b>{title}</b>" + (f"<br><span style='color:{MUTED};font-size:11px'>{sub}</span>" if sub else "")
        pad = "spacingLeft=64;align=left;" if icon else "align=center;"
        cid = self.add(label, BASE + f"rounded=1;arcSize=6;strokeColor={color};fillColor={fill};fontColor={FG};"
                       f"fontSize=13;verticalAlign=middle;strokeWidth=1.5;{pad}", x, y, w, h, cid)
        if icon:
            self.icon("", icon, color, x + 12, y + (h - 44) / 2, service=service, size=44)
        return cid

    def icon(self, label, name, color, x, y, service=False, size=48, side="below", cid=None, onborder=False):
        if service:  # AWS service icon: coloured square, white symbol
            shape = f"fillColor={color};strokeColor=#ffffff;shape=mxgraph.aws4.resourceIcon;resIcon=mxgraph.aws4.{name};"
        else:  # resource icon: the symbol alone in the category colour
            shape = f"fillColor={color};strokeColor=none;pointerEvents=1;shape=mxgraph.aws4.{name};"
        pos = {"below": "verticalLabelPosition=bottom;verticalAlign=top;align=center;spacingTop=2;",
               "right": "labelPosition=right;verticalLabelPosition=middle;align=left;verticalAlign=middle;spacingLeft=8;",
               "left": "labelPosition=left;verticalLabelPosition=middle;align=right;verticalAlign=middle;spacingRight=8;",
               "above": "verticalLabelPosition=top;verticalAlign=bottom;align=center;spacingBottom=2;"}[side]
        if onborder:  # the label covers the frame border it sits on
            pos += f"labelBackgroundColor={BG};"
        return self.add(label, "html=1;fontFamily=Helvetica;aspect=fixed;dashed=0;fontSize=11;whiteSpace=nowrap;"
                        f"fontColor={FG};{pos}{shape}", x, y, size, size, cid)

    def link(self, src, tgt, color, pts=(), exit=None, entry=None, dashed=False, both=False, width=2):
        port = (f"exitX={exit[0]};exitY={exit[1]};exitDx=0;exitDy=0;" if exit else "") + \
               (f"entryX={entry[0]};entryY={entry[1]};entryDx=0;entryDy=0;" if entry else "")
        style = (BASE + port + f"edgeStyle=orthogonalEdgeStyle;rounded=1;endArrow=block;endFill=1;endSize=7;strokeColor={color};"
                 f"strokeWidth={width};" + ("dashed=1;dashPattern=6 4;" if dashed else "")
                 + ("startArrow=block;startFill=1;startSize=7;" if both else ""))
        way = "".join(f'<mxPoint x="{px}" y="{py}"/>' for px, py in pts)
        self.cells.append(f'<mxCell id="{self._id()}" value="" style={quoteattr(style)} edge="1" parent="1" source="{src}" '
                          f'target="{tgt}"><mxGeometry relative="1" as="geometry"><Array as="points">{way}</Array></mxGeometry></mxCell>')

    def tag(self, html, x, y, w, color, align="left", h=30):
        """A flow label on the page background, in the colour of its line."""
        return self.text(html, x, y, w, h, size=11, color=color, align=align, bold=True)

    def header(self, title, sub):
        self.text(title, 20, 8, 1400, 34, size=24, bold=True)
        self.text(sub, 20, 42, 1600, 20, size=12, color=MUTED)

    def write(self, path):
        xml = (f'<mxfile host="drawio"><diagram name={quoteattr(self.name)} id="{path.stem}">'
               f'<mxGraphModel grid="0" page="0" background="{BG}" math="0" shadow="0">'
               f'<root><mxCell id="0"/><mxCell id="1" parent="0"/>{"".join(self.cells)}</root></mxGraphModel></diagram></mxfile>\n')
        path.write_text(xml)
        print("wrote", path)


def legend(d, title, rows, x, y, w, h):
    d.frame(title, x, y, w, h, MUTED)
    d.add("<br>".join(rows), TEXT + f"align=left;verticalAlign=top;fontSize=12;fontColor={FG};", x + 14, y + 34, w - 28, h - 40)


def network():
    d = Diagram("CS3 network design")
    d.header("INNOVATECH CS3 · NETWORK DESIGN",
             "AWS eu-central-1 and the Fontys netlab office · target design, 23 November 2026 · built now: VPC, subnets, NAT, the 3 k3s nodes, RDS (database hr) · ① to ⑥ match the traffic table below")

    # User access layer
    d.frame("User access layer", 20, 76, 1780, 104, MUTED, dashed=True)
    d.icon("<b>IT ADMINS (2)</b><br><span style='color:#9DA7B3'>AWS SSO + Systems Manager, no SSH</span>",
           "users", FG, 196, 104, side="right", cid="admins")
    d.icon("<b>HR STAFF AND EMPLOYEES</b><br><span style='color:#9DA7B3'>web browser, anywhere</span>",
           "users", FG, 825, 104, side="right", cid="users")

    # AWS
    d.frame("AWS Cloud", 20, 210, 1170, 1025, FG, icon="cloud")
    d.icon("<b>Amazon CloudFront</b><br><span style='color:#9DA7B3'>TLS on *.cloudfront.net</span>",
           "cloudfront", NET, 825, 238, service=True, side="right", cid="cf")
    d.frame("Region eu-central-1 (Frankfurt)", 40, 320, 1130, 895, "#2EC4C6", dashed=True, icon="region")
    d.frame("VPC innovatech-cs3 · 10.50.0.0/16", 60, 380, 900, 620, NET, icon="vpc")
    d.icon("Internet gateway", "internet_gateway", NET, 360, 356, side="above", cid="igw")
    d.frame("Availability zone a", 80, 440, 420, 540, WEB, dashed=True)
    d.frame("Availability zone b", 520, 440, 380, 540, WEB, dashed=True)

    pub, app, dat = "#16240F", "#0C2629", "#0C2629"
    d.frame("Public subnet · 10.50.0.0/24", 95, 475, 390, 120, STOR, fill=pub, icon="subnet")
    d.frame("Public subnet · 10.50.1.0/24", 535, 475, 350, 120, STOR, fill=pub, icon="subnet")
    d.frame("Private app subnet · 10.50.10.0/24", 95, 610, 390, 185, "#2EC4C6", fill=app, icon="subnet")
    d.frame("Private app subnet · 10.50.11.0/24", 535, 610, 350, 185, "#2EC4C6", fill=app, icon="subnet")
    d.frame("Private data subnet · 10.50.20.0/24", 95, 810, 390, 155, "#2EC4C6", fill=dat, icon="subnet")
    d.frame("Private data subnet · 10.50.21.0/24", 535, 810, 350, 155, "#2EC4C6", fill=dat, icon="subnet")

    sg = BASE + f"rounded=0;fillColor=none;strokeColor={SEC};dashed=1;dashPattern=3 3;verticalAlign=bottom;align=left;spacingLeft=6;spacingBottom=2;fontColor={SEC};fontSize=10;"
    d.add("sg nodes", sg, 110, 642, 360, 145)
    d.add("sg nodes", sg, 550, 642, 320, 145)
    d.add("sg db: 5432 from sg nodes only", sg, 110, 840, 360, 118)
    d.icon("NAT gateway<br><span style='color:#9DA7B3'>egress only</span>", "nat_gateway", NET, 360, 520, side="left", cid="nat")
    d.icon("Application Load Balancer<br><span style='color:#9DA7B3'>in both public subnets</span>",
           "application_load_balancer", NET, 825, 520, side="left", cid="alb")
    d.icon("<b>k3s server</b><br>10.50.10.10 · t3.small<br><span style='color:#9DA7B3'>control plane only</span>",
           "t3_instance", COMP, 160, 652, cid="srv")
    d.icon("<b>k3s agent 1</b><br>t3.medium<br><span style='color:#9DA7B3'>workloads</span>", "t3_instance", COMP, 360, 652,
           side="left", cid="ag1")
    d.icon("<b>k3s agent 2</b><br>t3.medium<br><span style='color:#9DA7B3'>workloads</span>", "t3_instance", COMP, 825, 652, side="left", cid="ag2")
    d.icon("<b>RDS PostgreSQL 18.6</b><br><span style='color:#9DA7B3'>gp2 · encrypted · database hr</span>",
           "rds_postgresql_instance", DB, 360, 850, cid="rds")
    d.icon("<b>Multi-AZ standby</b><br><span style='color:#9DA7B3'>option, off now</span>",
           "rds_postgresql_instance", DB, 825, 850, side="left", cid="standby")
    d.icon("Virtual private<br>gateway", "vpn_gateway", NET, 936, 500, cid="vgw", onborder=True)

    d.frame("Regional services · outside the VPC, over HTTPS 443", 60, 1040, 1090, 160, MUTED)
    services = [("Step Functions", "workflows · P3-01", "step_functions", INTEG),
                ("Lambda", "workflow steps", "lambda", COMP),
                ("Secrets Manager", "DB password · P3-04", "secrets_manager", SEC),
                ("IAM", "roles · P3-09", "identity_and_access_management", SEC),
                ("CloudWatch", "logs, alarms · P3-05", "cloudwatch_2", INTEG),
                ("CloudTrail", "API audit · P3-01", "cloudtrail", INTEG),
                ("SNS", "e-mail to HR", "sns", INTEG),
                ("S3", "state, archive", "s3", STOR),
                ("Budgets", "cost · P3-12", "budgets", STOR),
                ("Systems Manager", "Run Command · P3-02", "systems_manager", INTEG)]
    for i, (name, sub, icon, color) in enumerate(services):
        d.icon(f"<b>{name}</b><br><span style='color:#9DA7B3'>{sub}</span>", icon, color, 92 + i * 104, 1070,
               service=True, cid="ssm" if icon == "systems_manager" else None)

    # Fontys netlab
    d.frame("Fontys netlab vSphere · the office", 1220, 380, 580, 855, MUTED, icon="onprem")
    d.icon("<b>Fontys NAT</b><br><span style='color:#9DA7B3'>145.220.75.5</span>", "router", NET, 1300, 500, side="right", cid="fnat")
    d.icon("<b>fw01 · office firewall</b><br>192.168.121.10<br><span style='color:#9DA7B3'>nftables · quarantine set · P3-07</span>",
           "customer_gateway", NET, 1300, 640, side="right", cid="fw01")
    d.frame("PVlanA · workstations · 10.10.10.0/24", 1240, 770, 540, 200, MUTED, fill="#161B22", at="bottom")
    d.icon("<b>ws-&lt;employee&gt;</b><br><span style='color:#9DA7B3'>role apps · P3-03</span>", "client", FG, 1300, 820, cid="ws")
    d.icon("<b>ws-&lt;new employee&gt;</b><br><span style='color:#9DA7B3'>quarantined · P3-02</span>", "client", SEC, 1600, 820, cid="wsq")
    d.text("Ubuntu Desktop 24.04, one VM per employee", 1254, 912, 400, 20, color=MUTED)
    d.frame("PVlanB · servers · 10.10.20.0/24", 1240, 1010, 540, 210, MUTED, fill="#161B22", at="bottom")
    d.icon("<b>mgmt VM</b> · 10.10.20.20<br><span style='color:#9DA7B3'>Terraform + Ansible</span>",
           "traditional_server", FG, 1440, 1070, cid="mgmt")
    d.icon("<b>vCenter</b><br><span style='color:#9DA7B3'>Ubuntu template</span>", "traditional_server", FG, 1660, 1070, cid="vc")
    d.text("ws01, ws02 and srv01 from Case Study 2 stay as they are", 1254, 1160, 500, 20, color=MUTED)

    # Flows; each label sits beside its line on the page background
    d.link("users", "cf", WEB)
    d.tag("① HTTPS 443", 859, 172, 120, WEB)
    d.link("cf", "alb", WEB)
    d.tag("① HTTP 80 · CloudFront prefix list only", 859, 292, 260, WEB, h=18)
    d.link("alb", "ag2", WEB)
    d.tag("① Traefik NodePort", 690, 572, 151, WEB, align="right", h=18)
    d.link("ag1", "rds", DB)
    d.tag("② 5432 TLS", 392, 760, 76, DB, h=18)
    d.link("nat", "igw", NET, dashed=True)
    d.tag("⑤ egress · P3-07", 392, 420, 130, NET, h=18)
    d.link("vgw", "fnat", VPN, both=True, width=3)
    d.tag("Site-to-Site VPN<br>2 × IPsec · BGP AS 65010", 990, 482, 180, VPN)
    d.link("fnat", "fw01", VPN, both=True, width=3)
    d.tag("WAN", 1258, 594, 50, VPN, align="right", h=18)
    d.link("fw01", "ws", FG, exit=(0.5, 1), entry=(0.5, 0))
    d.tag("③ RDP 3389<br>Guacamole only", 1206, 716, 110, FG, align="right")
    d.link("fw01", "wsq", SEC, dashed=True, exit=(0.5, 1), entry=(0.5, 0), pts=[(1324, 740), (1624, 740)])
    d.tag("quarantine: SSM 443 + updates only", 1380, 718, 240, SEC, h=18)
    d.link("ssm", "mgmt", INTEG, dashed=True, exit=(1, 0.5), entry=(0, 0.5))
    d.tag("④ Run Command<br>agent polls out 443", 1250, 1040, 150, INTEG)
    d.link("mgmt", "vc", FG)
    d.tag("443", 1570, 1076, 40, FG, h=18)
    d.link("admins", "ssm", OPS, dashed=True, exit=(0.5, 1), entry=(0.5, 0), pts=[(220, 196), (8, 196), (8, 1020), (1052, 1020)])
    d.tag("⑥ Systems Manager session · k3s API tunnel · P3-09", 236, 186, 360, OPS, h=18)

    legend(d, "Allowed traffic (everything else is denied)", [
        "① Browser → CloudFront (HTTPS 443) → load balancer (HTTP 80, CloudFront prefix list only) → Traefik on the k3s agents · P3-07",
        "② Pods labelled db-access → RDS PostgreSQL 5432 over TLS; inside the cluster only paths a NetworkPolicy allows · P3-04, P3-06",
        "③ Guacamole (namespace desktop) → ws-&lt;employee&gt; RDP 3389 over the VPN and fw01, after the baseline check · P3-02, P3-10",
        "④ Systems Manager → mgmt VM: Run Command; the VM polls out over HTTPS 443 · mgmt VM → vCenter 443 · P3-01",
        "⑤ Cluster nodes → internet only through the NAT gateway · P3-07",
        "⑥ IT admins → Systems Manager session → tunnel to the k3s API; no SSH, no public API · P3-09"], 20, 1265, 1170, 175)
    legend(d, "Isolation", [
        "No public IP on any node or database",
        "Data subnets have no internet route",
        "Default-deny NetworkPolicy per namespace · P3-06",
        "sg db accepts 5432 from sg nodes only",
        "New workstations stay quarantined until the baseline passes · P3-02",
        "CS2 used 10.30/16 and 10.40/16, so CS3 uses 10.50/16"], 1220, 1265, 580, 175)
    d.write(OUT / "network-aws.drawio")


def architecture():
    d = Diagram("CS3 logical architecture")
    d.header("INNOVATECH CS3 · LOGICAL ARCHITECTURE",
             "Services in AWS, workstations in the Fontys netlab · revised 2 December 2026: central directory dc01 behind Keycloak (red, not built yet) · solid = request flow, dashed = automation")

    d.frame("User access layer", 20, 76, 1780, 104, MUTED, dashed=True)
    d.icon("<b>HR STAFF (3)</b><br><span style='color:#9DA7B3'>start onboarding and offboarding</span>",
           "users", FG, 166, 104, side="right", cid="hr")
    d.icon("<b>EMPLOYEES</b><br><span style='color:#9DA7B3'>log in, use their own desktop in the browser</span>",
           "users", FG, 640, 104, side="right")
    d.icon("<b>IT ADMINS (2)</b><br><span style='color:#9DA7B3'>AWS SSO + Systems Manager, no SSH</span>",
           "users", FG, 1300, 104, side="right")

    d.frame("AWS sandbox · eu-central-1 · VPC in two availability zones", 20, 210, 1780, 700, FG, icon="cloud", at="top-right")
    d.box("CloudFront", "HTTPS 443 · TLS", 60, 300, 260, 80, NET, cid="cf", icon="cloudfront")
    d.box("Load balancer", "public subnets · HTTP 80", 60, 440, 260, 80, NET, cid="alb", icon="elastic_load_balancing")
    d.box("Site-to-Site VPN", "2 × IPsec · BGP", 60, 760, 260, 80, VPN, cid="vpn", icon="site_to_site_vpn")

    d.frame("k3s cluster on EC2 · private subnets", 370, 290, 815, 580, COMP, fill="#1A1408")
    d.add("<b>TRAEFIK INGRESS</b><br><span style='color:#9DA7B3;font-size:11px'>/ · /api · /auth · /desktop</span>",
          BASE + f"rounded=1;arcSize=6;strokeColor={COMP};fillColor=#161B22;fontColor={FG};fontSize=12;horizontal=0;strokeWidth=1.5;",
          395, 330, 60, 470, cid="traefik")
    d.box("observability", "Prometheus · Grafana · Fluent Bit<br>P3-05, P3-11", 830, 360, 330, 110, COMP, cid="obs")
    d.text("1 server (control plane) + 2 agents in zones a and b<br>default-deny NetworkPolicy in every namespace · P3-06<br>"
           "Pod Security: restricted for hr-*, baseline for the rest", 480, 360, 330, 110, size=11, color=MUTED)
    d.box("hr-test", "the same app, acceptance (DTAP)", 480, 500, 330, 110, COMP)
    d.box("hr-portal", "portal + API, production · P3-04", 830, 500, 330, 110, COMP, cid="portal")
    d.box("desktop", "Guacamole · desktop in the browser · P3-10", 480, 640, 330, 110, COMP, cid="gua")
    d.box("identity", "Keycloak · the one identity: SSO, roles, MFA<br>writes users to the directory · P3-10", 830, 640, 330, 110, COMP, cid="kc")

    d.box("CloudWatch · Budgets · SNS", "logs · alarms · cost · e-mail · P3-11, P3-12", 1320, 300, 440, 80, INTEG, cid="cw", icon="cloudwatch_2")
    d.box("RDS PostgreSQL", "databases hr + keycloak · gp2 · P3-04", 1320, 420, 440, 80, DB, cid="rds", icon="rds")
    d.box("Secrets Manager + IAM", "DB password · least-privilege roles · P3-09", 1320, 540, 440, 80, SEC, icon="secrets_manager")
    d.box("Step Functions + Lambda", "onboard · offboard · audit trail · P3-01", 1320, 660, 440, 80, INTEG, cid="sfn", icon="step_functions")
    d.box("Systems Manager", "Run Command · State Manager · P3-02", 1320, 780, 440, 80, INTEG, cid="ssm", icon="systems_manager")

    d.frame("Fontys netlab vSphere · the office", 20, 950, 1780, 260, MUTED, icon="onprem", at="bottom")
    d.box("fw01 firewall", "VPN · nftables · quarantine · P3-07", 60, 1030, 260, 90, NET, cid="fw01", icon="customer_gateway", service=False)
    d.box("Workstations ws-&lt;employee&gt;", "Windows 10 (HR, Finance) · Ubuntu 24.04 (Developer, IT)<br>"
          "domain members · quarantine → baseline → role apps · P3-02, P3-03", 440, 1020, 410, 110, FG, cid="ws")
    d.box("Directory dc01", "Samba AD · 10.10.20.30 · Kerberos + LDAP<br>accounts come from Keycloak · P3-10",
          930, 1020, 320, 110, SEC, cid="dc", icon="traditional_server", service=False)
    d.box("Management VM mgmt01", "workstation.py · govc · pyvmomi<br>domain member · 10.10.20.20",
          1400, 1020, 360, 110, FG, cid="mgmt", icon="traditional_server", service=False)

    d.link("hr", "cf", WEB, exit=(0.5, 1), entry=(0.5, 0))
    d.tag("HTTPS 443", 196, 250, 90, WEB, h=18)
    d.link("cf", "alb", WEB)
    d.tag("HTTP 80", 196, 400, 80, WEB, h=18)
    d.link("alb", "traefik", WEB, entry=(0, 0.3191))
    d.link("obs", "cw", INTEG, dashed=True, exit=(1, 0.18), entry=(0, 0.5), pts=[(1210, 380), (1210, 340)])
    d.tag("logs", 1250, 318, 50, INTEG, h=18)
    d.link("portal", "rds", DB, exit=(1, 0.2), entry=(0, 0.5), pts=[(1245, 522), (1245, 460)])
    d.tag("5432", 1255, 438, 50, DB, h=18)
    d.link("portal", "sfn", INTEG, dashed=True, exit=(1, 0.8), entry=(0, 0.5), pts=[(1200, 588), (1200, 700)])
    d.tag("start onboarding", 1203, 678, 116, INTEG, h=18)
    d.link("sfn", "kc", INTEG, dashed=True, exit=(0, 0.75), entry=(1, 0.7364))
    d.tag("create user,<br>set groups · P3-01", 1194, 726, 124, INTEG)
    d.link("sfn", "ssm", INTEG, dashed=True)
    d.tag("Run Command", 1550, 750, 120, INTEG, h=18)
    d.link("ssm", "mgmt", INTEG, dashed=True, exit=(0.5, 1), entry=(0.389, 0))
    d.tag("build or remove the workstation", 1550, 922, 230, INTEG, h=18)
    d.link("mgmt", "ws", OPS, dashed=True, exit=(0.5, 1), entry=(0.75, 1), pts=[(1580, 1160), (747.5, 1160)])
    d.tag("clone, first settings, join to the domain · vCenter 443", 1000, 1164, 380, OPS, h=18)
    d.link("gua", "ws", FG)
    d.tag("RDP 3389 over the VPN, via fw01 · P3-10", 655, 922, 300, FG, h=18)
    d.link("kc", "dc", SEC, exit=(0.5, 1), entry=(0.203, 0))
    d.tag("LDAPS 636 over the VPN · user federation", 1005, 922, 300, SEC, h=18)
    d.link("ws", "dc", SEC)
    d.tag("sign-in<br>Kerberos", 856, 1036, 70, SEC)
    d.link("mgmt", "dc", SEC, dashed=True)
    d.tag("computer account<br>LDAPS 636", 1262, 1036, 130, SEC)
    d.link("vpn", "fw01", VPN, both=True, width=3)
    d.tag("IPsec", 200, 922, 50, VPN, h=18)
    d.link("fw01", "ws", NET)
    d.tag("opens after<br>the baseline", 330, 1036, 100, NET)
    d.write(OUT / "architecture.drawio")


if __name__ == "__main__":
    network()
    architecture()
