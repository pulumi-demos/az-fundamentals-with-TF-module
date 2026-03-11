import pulumi
from pulumi_azure_native import resources, network, compute
import pulumi_azurevm as azurevm
from pulumi_random import random_string
import pulumi_tls as tls
import base64

from network_cr import Network


# Import the program's configuration settings
config = pulumi.Config()
vm_name = config.get("vmName", "my-server")
vm_size = config.get("vmSize", "Standard_A1_v2")
location_setting = config.get("location")
os_image = config.get("osImage", "Debian:debian-11:11:latest")
admin_username = config.get("adminUsername", "pulumiuser")
service_port = config.get("servicePort", "80")


os_image_publisher, os_image_offer, os_image_sku, os_image_version = os_image.split(":")

# Create an SSH key
ssh_key = tls.PrivateKey(
    "ssh-key",
    algorithm = "RSA",
    rsa_bits = 4096,
)

network_config = Network("my-network")

# Define a script to be run when the VM starts up
init_script = f"""#!/bin/bash
    echo '<!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="utf-8">
        <title>Hello, world!</title>
    </head>
    <body>
        <h1>Hello, world! 👋</h1>
        <p>Deployed with 💜 by <a href="https://pulumi.com/">Pulumi</a>.</p>
    </body>
    </html>' > index.html
    sudo python3 -m http.server {service_port} &
    """

#Create the virtual machine
vm = compute.VirtualMachine(
    "vm",
    resource_group_name=network_config.resource_group.name,
    network_profile=compute.NetworkProfileArgs(
        network_interfaces=[
            compute.NetworkInterfaceReferenceArgs(
                id=network_config.network_interface.id,
                primary=True,
            )
        ]
    ),
    hardware_profile=compute.HardwareProfileArgs(
        vm_size=vm_size,
    ),
    location="eastus2",
    os_profile=compute.OSProfileArgs(
        computer_name=vm_name,
        admin_username=admin_username,
        custom_data=base64.b64encode(bytes(init_script, "utf-8")).decode("utf-8"),
        linux_configuration=compute.LinuxConfigurationArgs(
            disable_password_authentication=True,
            ssh=compute.SshConfigurationArgs(
                public_keys=[
                    compute.SshPublicKeyArgs(
                        key_data=ssh_key.public_key_openssh,
                        path=f"/home/{admin_username}/.ssh/authorized_keys",
                    ),
                ],
            ),
        ),
    ),
    storage_profile=compute.StorageProfileArgs(
        os_disk=compute.OSDiskArgs(
            name=f"{vm_name}-osdisk",
            create_option=compute.DiskCreateOption.FROM_IMAGE,
        ),
        image_reference=compute.ImageReferenceArgs(
            publisher=os_image_publisher,
            offer=os_image_offer,
            sku=os_image_sku,
            version=os_image_version,
        ),
    ),
)


# Once the machine is created, fetch its IP address and DNS hostname
vm_address = vm.id.apply(
    lambda id: network.get_public_ip_address_output(
        resource_group_name=network_config.resource_group.name,
        public_ip_address_name=network_config.public_ip.name,
    )
)

# Export the VM's hostname, public IP address, HTTP URL, and SSH private key
pulumi.export(
    "ip",
    vm_address.ip_address
)
pulumi.export(
    "hostname",
    vm_address.dns_settings.apply(
        lambda settings: settings.fqdn
    )
)
pulumi.export(
    "url",
    vm_address.dns_settings.apply(
        lambda settings: f"http://{settings.fqdn}:{service_port}"
    ),
)
pulumi.export(
    "privatekey",
    ssh_key.private_key_openssh,
)

# ****** CREATE VM USING TF MODULE ******** #

tf_vm = azurevm.Module(
    "tf-vm",
    # Required inputs
    name="tf-vm",
    resource_group_name=network_config.resource_group.name,
    location="eastus2",
    size=vm_size,
    image_os="linux",
    subnet_id=network_config.subnet.id,
    os_disk={
        "caching": "ReadWrite",
        "storage_account_type": "Standard_LRS",
    },
    # Optional inputs
    admin_username=admin_username,
    admin_ssh_keys=[
        {
            "public_key": ssh_key.public_key_openssh,
            "username": admin_username,
        }
    ],
    source_image_reference={
        "publisher": os_image_publisher,
        "offer": os_image_offer,
        "sku": os_image_sku,
        "version": os_image_version,
    },
    custom_data=base64.b64encode(bytes(init_script, "utf-8")).decode("utf-8"),

)

# Get the VM ID from the Terraform module output
vm_id = tf_vm.vm_id

# Get the public IP address details after VM creation
vm_address = network_config.public_ip

# Export the VM's hostname, public IP address, HTTP URL, and SSH private key
pulumi.export("tf-ip", vm_address.ip_address)
pulumi.export("tf-hostname", vm_address.dns_settings.apply(lambda settings: settings.fqdn))
pulumi.export(
    "url",
    vm_address.dns_settings.apply(
        lambda settings: f"http://{settings.fqdn}:{service_port}"
    ),
)
pulumi.export("tf-privatekey", ssh_key.private_key_openssh)
pulumi.export("tf_vm_name", tf_vm.vm_name)
