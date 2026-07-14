import pulumi
from pulumi_azure_native import network, resources
from pulumi_random import random_string
import pulumi_vnet as vnet

config = pulumi.Config()
vm_name = config.get("vmName", "my-server")
location_setting = config.get("location")
service_port = config.get("servicePort", "80")


class Network(pulumi.ComponentResource):
   def __init__(self, name:str, opts:pulumi.ResourceOptions = None):
        super().__init__("custom:resource:network", name, {}, opts)


        # Create a resource group
        self.resource_group = resources.ResourceGroup("resource-group")

        # Use a random string to give the VM a unique DNS name
        self.domain_name_label = random_string.RandomString(
            "domain-label",
            length=8,
            upper=False,
            special=False,
        ).result.apply(lambda result: f"{vm_name}-{result}")

        self.virtual_network = network.VirtualNetwork(
            "network",
            resource_group_name=self.resource_group.name,
            address_space=network.AddressSpaceArgs(
                address_prefixes=[
                    "10.0.0.0/16",
                ],
            ),
            opts=pulumi.ResourceOptions(parent=self)
        )
        
        #create subnet 
        self.subnet = network.Subnet("subnet",
            address_prefix="10.0.1.0/24",
            resource_group_name= self.resource_group.name,
            subnet_name=f"{vm_name}-subnet",
            virtual_network_name= self.virtual_network.name,
            opts=pulumi.ResourceOptions(parent=self)
        )
        # Create a public IP address for the VM
        self.public_ip = network.PublicIPAddress(
            "public-ip",
            resource_group_name=self.resource_group.name,
            public_ip_allocation_method=network.IpAllocationMethod.DYNAMIC,
            dns_settings=network.PublicIPAddressDnsSettingsArgs(
                domain_name_label=self.domain_name_label,
            ),
            opts=pulumi.ResourceOptions(parent=self)
        )
        # Create a security group allowing inbound access over ports 80 (for HTTP) and 22 (for SSH)
        self.security_group = network.NetworkSecurityGroup(
            "security-group",
            resource_group_name=self.resource_group.name,
            security_rules=[
                network.SecurityRuleArgs(
                    name=f"{vm_name}-securityrule",
                    priority=1000,
                    direction=network.AccessRuleDirection.INBOUND,
                    access="Allow",
                    protocol="Tcp",
                    source_port_range="*",
                    source_address_prefix="*",
                    destination_address_prefix="*",
                    destination_port_ranges=[
                        service_port,
                        "22",
                    ],
                ),
            ],
            opts=pulumi.ResourceOptions(parent=self)
        )

        # Create a network interface with the virtual network and security group.
        # No public IP is associated directly with the NIC to comply with the
        # network-interface-no-public-ip policy (prohibit direct public exposure).
        self.network_interface = network.NetworkInterface(
            "network-interface",
            resource_group_name=self.resource_group.name,
            network_security_group=network.NetworkSecurityGroupArgs(
                id=self.security_group.id,
            ),
            ip_configurations=[
                network.NetworkInterfaceIPConfigurationArgs(
                    name=f"{vm_name}-ipconfiguration",
                    private_ip_allocation_method=network.IpAllocationMethod.DYNAMIC,
                    subnet=network.SubnetArgs(
                        id=self.subnet.id,
                    ),
                ),
            ],
            opts=pulumi.ResourceOptions(parent=self)
        )

        #register the component outputs
        self.register_outputs({
            "vpc_id": self.virtual_network.id,
            "public_ip": self.public_ip,
            "subnet_id": self.subnet.id,
            "network_interface": self.network_interface.id,
            "sec_group_id": self.security_group.id,
            "resource_group": self.resource_group.name
        })

