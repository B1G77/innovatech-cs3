# mgmt01: the management VM in the office (PVlanB). The onboarding workflow in AWS reaches it through
# Systems Manager Run Command and it clones a workstation per new employee through vCenter
# (/opt/innovatech/workstation.sh, Ansible role "mgmt"). AWS itself cannot reach vCenter.
# The other office VMs (fw01, srv01) were built in Case Study 2 and stay in that state; the CS2 desktops
# ws01 and ws02 were removed on 2 Dec 2026. vSphere folders: Network (fw01, mgmt01, srv01), Workstations.

locals {
  mgmt_ip = "10.10.20.20"
  folder  = "_Courses/MA-NCA1/I544337/Network"
  pool    = "/Netlab-DC/host/Netlab-Cluster-B/Resources/_Courses-RP-B/MA-NCA1-RP/I544337"
  srv_net = "1197_I544337_PVlanB"
  server  = "/Netlab-DC/vm/_Templates/All Courses/Templ_Ubuntu-Linux_Server_24.04.3"
}

data "vsphere_datacenter" "dc" {
  name = "Netlab-DC"
}

data "vsphere_resource_pool" "pool" {
  name          = local.pool
  datacenter_id = data.vsphere_datacenter.dc.id
}

data "vsphere_datastore_cluster" "students" {
  name          = "DataCluster-Students"
  datacenter_id = data.vsphere_datacenter.dc.id
}

data "vsphere_network" "srv" {
  name          = local.srv_net
  datacenter_id = data.vsphere_datacenter.dc.id
}

data "vsphere_virtual_machine" "server" {
  name          = local.server
  datacenter_id = data.vsphere_datacenter.dc.id
}

resource "vsphere_virtual_machine" "mgmt01" {
  name                 = "mgmt01"
  folder               = local.folder
  resource_pool_id     = data.vsphere_resource_pool.pool.id
  datastore_cluster_id = data.vsphere_datastore_cluster.students.id
  num_cpus             = 1
  memory               = 2048
  guest_id             = data.vsphere_virtual_machine.server.guest_id
  firmware             = data.vsphere_virtual_machine.server.firmware
  scsi_type            = data.vsphere_virtual_machine.server.scsi_type

  network_interface {
    network_id   = data.vsphere_network.srv.id
    adapter_type = "vmxnet3"
  }

  disk {
    label            = "disk0"
    size             = data.vsphere_virtual_machine.server.disks[0].size
    thin_provisioned = true
  }

  clone {
    template_uuid = data.vsphere_virtual_machine.server.id
  }

  # The address comes later from first-settings.sh, over VMware Tools.
  wait_for_guest_net_timeout = 0

  lifecycle {
    ignore_changes = [clone, disk]
  }
}

# First settings over VMware Tools (SSH key, fixed address), then Systems Manager registration.
# Both scripts are safe to repeat; a new VM runs them again.
resource "terraform_data" "mgmt01_setup" {
  triggers_replace = [vsphere_virtual_machine.mgmt01.id]
  depends_on       = [aws_iam_role_policy.mgmt, aws_iam_role_policy_attachment.mgmt_ssm]

  provisioner "local-exec" {
    command = "${path.module}/files/first-settings.sh mgmt01 ${local.mgmt_ip}/24 10.10.20.1"
  }
  provisioner "local-exec" {
    command = "${path.module}/../../scripts/office/register.sh mgmt01 mgmt ${local.mgmt_ip}"
  }
}
