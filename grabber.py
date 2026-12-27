import ctypes
import json
import os
import subprocess
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

import oci

HOME = Path.home()
OCI_DIR = HOME / ".oci"
SSH_KEY = HOME / ".ssh" / "oracle_key"
TELEGRAM_FILE = Path(__file__).with_name("telegram.txt")
NAME = "free-arm-server"
WAIT_SECONDS = 120


def log(text):
    print(datetime.now().strftime("%d-%m %H:%M:%S"), text, flush=True)


def notify(text):
    if not TELEGRAM_FILE.exists():
        return
    try:
        lines = [x.strip() for x in TELEGRAM_FILE.read_text(encoding="utf-8-sig").splitlines() if x.strip()]
        data = urllib.parse.urlencode({"chat_id": lines[1], "text": text}).encode()
        urllib.request.urlopen(f"https://api.telegram.org/bot{lines[0]}/sendMessage", data, timeout=20)
    except Exception as error:
        log(f"Telegram message failed: {error}")


def load_config():
    path = next((p for p in (OCI_DIR / "config", OCI_DIR / "config.txt") if p.exists()), None)
    if not path:
        raise SystemExit(f"Config file not found in {OCI_DIR}")
    keys = [p for p in OCI_DIR.glob("*.pem") if "public" not in p.name.lower()]
    if not keys:
        raise SystemExit(f"Private key (.pem) not found in {OCI_DIR}")
    values = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.split("#")[0].strip()
    values["key_file"] = str(max(keys, key=lambda p: p.stat().st_mtime))
    oci.config.validate_config(values)
    return values


def ssh_public_key():
    public = SSH_KEY.with_name("oracle_key.pub")
    if not public.exists():
        SSH_KEY.parent.mkdir(exist_ok=True)
        subprocess.run(["ssh-keygen", "-t", "ed25519", "-f", str(SSH_KEY), "-N", ""], check=True)
    return public.read_text().strip()


def find(call, **kwargs):
    items = oci.pagination.list_call_get_all_results(call, **kwargs).data
    return next((i for i in items if i.display_name == NAME and i.lifecycle_state not in ("TERMINATED", "TERMINATING")), None)


def make_network(net, tenancy):
    models = oci.core.models
    vcn = find(net.list_vcns, compartment_id=tenancy)
    if not vcn:
        log("Creating network")
        vcn = net.create_vcn(models.CreateVcnDetails(compartment_id=tenancy, display_name=NAME, cidr_block="10.0.0.0/16")).data
    vcn = oci.wait_until(net, net.get_vcn(vcn.id), "lifecycle_state", "AVAILABLE").data
    gateway = find(net.list_internet_gateways, compartment_id=tenancy, vcn_id=vcn.id)
    if not gateway:
        gateway = net.create_internet_gateway(models.CreateInternetGatewayDetails(compartment_id=tenancy, vcn_id=vcn.id, display_name=NAME, is_enabled=True)).data
    rule = models.RouteRule(destination="0.0.0.0/0", destination_type="CIDR_BLOCK", network_entity_id=gateway.id)
    net.update_route_table(vcn.default_route_table_id, models.UpdateRouteTableDetails(route_rules=[rule]))
    subnet = find(net.list_subnets, compartment_id=tenancy, vcn_id=vcn.id)
    if not subnet:
        subnet = net.create_subnet(models.CreateSubnetDetails(compartment_id=tenancy, vcn_id=vcn.id, display_name=NAME, cidr_block="10.0.0.0/24")).data
    oci.wait_until(net, net.get_subnet(subnet.id), "lifecycle_state", "AVAILABLE")
    log("Network ready")
    return subnet.id


def public_ip(compute, net, tenancy, instance):
    oci.wait_until(compute, compute.get_instance(instance.id), "lifecycle_state", "RUNNING", max_wait_seconds=900)
    attachment = compute.list_vnic_attachments(tenancy, instance_id=instance.id).data[0]
    return net.get_vnic(attachment.vnic_id).data.public_ip


def with_retry(step):
    while True:
        try:
            return step()
        except oci.exceptions.ServiceError as error:
            if error.status != 429 and error.status < 500:
                message = f"Stopped: {error.status} {error.code} - {error.message}"
                log(message)
                notify(message)
                raise SystemExit(1)
            log("Oracle is busy, trying again in 2 minutes")
        except oci.exceptions.RequestException as error:
            log(f"Connection problem, trying again in 2 minutes ({error})")
        time.sleep(WAIT_SECONDS)


def main():
    if os.name == "nt":
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    config = load_config()
    tenancy = config["tenancy"]
    compute = oci.core.ComputeClient(config)
    net = oci.core.VirtualNetworkClient(config)
    identity = oci.identity.IdentityClient(config)
    key = ssh_public_key()
    subnet_id = with_retry(lambda: make_network(net, tenancy))
    domains = with_retry(lambda: [d.name for d in identity.list_availability_domains(tenancy).data])
    images = with_retry(lambda: compute.list_images(tenancy, operating_system="Canonical Ubuntu", operating_system_version="24.04", shape="VM.Standard.A1.Flex", sort_by="TIMECREATED", sort_order="DESC").data)
    if not images:
        raise SystemExit("Ubuntu image not found")
    models = oci.core.models
    notify("Grabber started. You will get a message when the server is ready.")
    attempt = 0
    while True:
        attempt += 1
        wait = WAIT_SECONDS
        try:
            instance = find(compute.list_instances, compartment_id=tenancy)
            if not instance:
                details = models.LaunchInstanceDetails(
                    compartment_id=tenancy,
                    availability_domain=domains[attempt % len(domains)],
                    display_name=NAME,
                    shape="VM.Standard.A1.Flex",
                    shape_config=models.LaunchInstanceShapeConfigDetails(ocpus=2, memory_in_gbs=12),
                    source_details=models.InstanceSourceViaImageDetails(image_id=images[0].id, boot_volume_size_in_gbs=100),
                    create_vnic_details=models.CreateVnicDetails(subnet_id=subnet_id, assign_public_ip=True),
                    metadata={"ssh_authorized_keys": key},
                )
                instance = compute.launch_instance(details, retry_strategy=oci.retry.NoneRetryStrategy()).data
            log("Server grabbed, waiting for IP address")
            ip = public_ip(compute, net, tenancy, instance)
            message = f'Server ready. IP: {ip}\nLogin: ssh -i "{SSH_KEY}" ubuntu@{ip}'
            log(message)
            (Path(__file__).with_name("server.txt")).write_text(message, encoding="utf-8")
            notify(message)
            return
        except oci.exceptions.ServiceError as error:
            text = str(error.message)
            if "capacity" in text.lower():
                log(f"Try {attempt}: no free server right now")
            elif error.status == 429:
                wait = 300
                log(f"Try {attempt}: too many requests, waiting longer")
            elif error.status >= 500:
                log(f"Try {attempt}: Oracle is busy")
            else:
                message = f"Stopped: {error.status} {error.code} - {text}"
                log(message)
                notify(message)
                return
        except Exception as error:
            log(f"Try {attempt}: connection problem ({error})")
        time.sleep(wait)


if __name__ == "__main__":
    main()
