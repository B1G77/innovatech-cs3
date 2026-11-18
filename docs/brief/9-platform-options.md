# Managed Container Services (updated 2026-07-13T06:35:40Z)
1. Why do I need to learn this? 
 Understanding container orchestration platforms is crucial for modern IT professionals. While managed cloud services like AWS EKS represent one path to production deployments, the container ecosystem offers multiple options suited to different contexts—from local development environments to budget-conscious cloud deployments and enterprise production systems.
 For learning and development , lightweight Kubernetes distributions like k3s, Minikube, and Kind provide cost-effective environments to master container orchestration concepts without cloud expenses. These tools run on local machines or low-cost virtual machines, making them ideal for skill development and experimentation.
 For DevOps engineers , understanding the full spectrum of container platforms enables selecting appropriate tools for each context: local distributions for development, budget cloud options like Oracle OKE or Hetzner for staging, and managed services (EKS, GKE, AKS) for production where operational requirements justify the cost.
 For Cloud Architects , platform selection involves trade-offs between cost, complexity, portability, and management overhead. Google GKE consistently receives praise for ease of use and lower architectural decision burden. AWS EKS offers deep AWS integration but carries a steeper learning curve. Azure AKS provides good integration for Microsoft-centric environments.
 This knowledge prepares you for Case Studies where you will deploy container workloads. Understanding platform options lets you make informed decisions based on requirements rather than defaulting to the most expensive option.
 2. Basic description of this topic 
 Container orchestration platforms manage containerized applications across clusters of machines, handling deployment, scaling, networking, and health management. Options exist across a spectrum from local development tools to managed cloud services.
 Local/Free Kubernetes Distributions: Minikube, Kind (Kubernetes in Docker), k3s, k3d, and microk8s provide full Kubernetes functionality on local machines or single VMs. K3s in particular is recommended for learning—it includes high availability options and runs production workloads at companies using edge deployments.
 Budget Cloud Options: Oracle Academy Cloud offers a $300 credit to experiment with Kubernetes Engine (OKE). Hetzner Cloud provides Kubernetes clusters starting at approximately €6/month. Civo offers $250 credits for learning.
 Major Cloud Managed Services: Google GKE, AWS EKS, and Azure AKS provide enterprise-grade Kubernetes with managed control planes. AWS also offers ECS (Elastic Container Service), an AWS-native container orchestrator with simpler AWS integration but no Kubernetes portability.
 Free Learning Environments: Play with Kubernetes (labs.play-with-k8s.com) and Killercoda provide browser-based temporary clusters for experimentation without any installation.
 Cost Advisory: AWS EKS
 AWS EKS is available but not recommended unless you commit to strict cost management practices including automated cluster downscaling during non-usage periods and daily infrastructure destruction/recreation workflows. EKS carries significant operational costs and configuration complexity compared to alternatives.
 Case Study 3 operates independently from previous AWS-based exercises. You may choose any Kubernetes platform (GKE, AKS, Oracle OKE, Hetzner, local k3s) without disadvantage. Multi-cloud or hybrid setups combining your chosen Kubernetes platform with other cloud services are acceptable.
 3. Course materials 
 What will I learn? 
 Lecture material 
 Selfstudy materials 
 Local Kubernetes setup with k3s/Minikube/Kind 
 Hands-on demonstrations 
 k3s Documentation 
 Minikube Docs 
 Kind Documentation 
 AWS ECS architecture, Fargate vs EC2 launch types, task definitions 
 Amazon ECS Workshop 
 Amazon ECS Developer Guide 
 Cloud Kubernetes comparison (GKE, EKS, AKS) 
 Hands-on demonstrations 
 Google GKE Documentation 
 Amazon EKS User Guide 
 Free/Budget Kubernetes options 
 Free Kubernetes Repository (GitHub) 
 Play with Kubernetes 
 Killercoda 
 4. Additional sources 
 Topic 
 Learning Outcomes 
 Book 
 Reading Reference 
 Container Orchestration 
 Automation 
 Infrastructure Management Using Terraform, AWS, and GitHub Actions 
 Chapter 7: Spring Boot app on AWS EKS, Pages 285-320 
 Monitoring & Observability 
 Manage & Control 
 Monitoring Cloud-Native Applications 
 Chapter 1: Introduction to Modern Monitoring, Kubernetes Architecture Section
 Note: Examples use Minikube/Kind for local Kubernetes setup 
 Cloud Integration 
 Interoperability 
 AWS Container Deployment Options 
 EKS vs ECS Comparison: Architecture and Use Cases 
 Security & Networking 
 Securing 
 AWS Containers Blog 
 Security Best Practices: VPC networking, IAM roles, and service mesh 
 5. Version management 
 Version 
 Created by 
 Description 
 Approved by 
 0.1 
 G.Popov 
 Managed container services introduction for Period 2 
 0.2 
 G.Popov 
 Added EKS on Skill Builder 
 0.3 
 G.Popov 
 Expanded platform options: added local K8s distributions, budget cloud alternatives, and balanced cloud provider coverage 
 Platform Selection Guide: 
 Local Development (Free):
 Minikube: Standard local Kubernetes, single-node, good for learning basics
 Kind: Kubernetes in Docker containers, good for CI/CD testing
 k3s: Lightweight distribution, recommended for learning—includes HA option, production-ready (used in edge deployments)
 k3d: Runs k3s in Docker for easier local multi-node clusters
 microk8s: Canonical's lightweight Kubernetes, easy installation via snap
 Budget/Free Cloud Options:
 Oracle OKE with $300 credit: No credit card required! Connecting To Oracle Cloud 
 Hetzner Cloud: ~€6/month for 2-node k3s cluster (Europe-based, ARM available)
 Civo: $250 credit for 1 month, k3s-based managed Kubernetes. You'll need a credit card to register
 EduCloud at Fontys
 Enterprise Managed Services:
 Google GKE: Community consensus as " best Kubernetes experience "—easiest provisioning, fewest infrastructure decisions required, excellent Terraform modules. How to connect to Google Cloud 
 Azure AKS: Good for Microsoft-centric environments, improved significantly recently, cluster ready immediately
 AWS EKS: Deep AWS integration, steeper learning curve, more configuration decisions required, complex documentation
 Amazon ECS: AWS-native container orchestration, simpler than EKS but no Kubernetes portability

Source: Canvas course 15952, copied 2026-11-11.
