# Public endpoints on MetalLB LoadBalancers

By default the public endpoints of the services are OpenShift Routes. The `hci-public-lb` scenario of the `architecture` repository serves them through MetalLB `LoadBalancer` Services on a dedicated `publicapi` network instead. This page explains how to run it with CI Framework and how to debug it. The layout of the scenario itself (VIP, ports, certificates) is described in the [hci-public-lb README](https://github.com/openstack-k8s-operators/architecture/blob/main/examples/va/hci-public-lb/README.md).

## Enabling it

Select the scenario instead of `hci`, and add the reproducer scenario that gives the environment the `publicapi` network (VLAN 24) and a router VM:

```YAML
cifmw_architecture_scenario: hci-public-lb
```

```bash
ansible-playbook reproducer.yml \
    -e @scenarios/reproducers/va-hci.yml \
    -e @scenarios/reproducers/va-hci-public-lb.yml
```

Going back to `hci` restores the Routes, nothing else changes. The scenario runs these hooks, which are the ones that make the endpoints usable:

| Hook | Runs | Why |
|---|---|---|
| `public_endpoints_byo_cert.yml` | before the `control-plane` stage | The control plane CR references the certificate and CA secrets when it is reconciled, so they must exist first. |
| `public_endpoints_dns.yml` | before the `control-plane` stage | The hostnames are not registered by the operators. They are added to the dnsmasq of the hypervisor. |
| `public_endpoints_router.yml` | `post_infra` | Enables forwarding on the router VM and routes the `publicapi` subnet through it from controller-0. |
| `public_endpoints_policy_routing.yml` | after `control-plane` and after `edpm-post-ceph-deployment` | Replies of the public Services must leave through the `publicapi` gateway. The Services of heat, manila, aodh and watcher only exist after the post-ceph stage. |

Each hook documents its parameters in the header of its playbook. They read the hostnames and the VIP from the architecture overlay, located by `cifmw_public_endpoints_overlay` (set by `va-hci-public-lb.yml`), so those values are defined in one place.

## IPv4 only

The scenario and its hooks are IPv4 only today. A single-stack IPv6 environment is a valid use of MetalLB public endpoints, but it is not supported yet and needs a scenario of its own. Dual-stack (a VIP with both families) is not planned. What would have to change for IPv6:

- the `publicapi` network of the reproducer scenario needs an IPv6 prefix, and the hooks read `network_v4` / `ip_v4` of the networking environment definition (`public_endpoints_network.yml`)
- `public_endpoints_router.yml` configures the router with IPv4 only (`ipv4.method`, `net.ipv4.ip_forward`, `ipv4.routes`, `ip route`), IPv6 needs the matching IPv6 settings
- `public_endpoints_policy_routing.yml` builds IPv4 rules and an IPv4 default route from the cluster and service CIDRs
- the cluster must be IPv6 (pods need a route to the VIP), and MetalLB needs an IPv6 address pool
- `public_endpoints_dns.yml` and the overlay parsing already accept an IPv6 VIP: the `host-record` carries it and the local-only zone keeps the missing A record from being forwarded upstream

## Prerequisites

- **A VIP pool.** All public endpoints share one VIP of a `publicapi` MetalLB pool (`allow-shared-ip`), each service on its own front port. Without the pool the Services get no address.
- **DNS.** The endpoint hostnames (`<service>.public.openstack.lab`) must resolve to the VIP for every client: the lab VMs, the EDPM nodes and the pods in the cluster.
- **CA trust.** Every public endpoint uses a bring-your-own certificate with all the hostnames as SANs. Clients must trust its CA (`combined-ca-bundle`).

## Troubleshooting

The failures below look unrelated to their cause, so check them in this order.

**DNS fails for one of the three clients.** Test the name from the lab VM, from an EDPM node and from a pod in the cluster. The pod case is the least obvious: a broken name there breaks every `openstack` command run in the `openstackclient` pod. Check that the records are in the hypervisor dnsmasq (`public_endpoints_dns.yml`, state `present`). Records are matched by whole line: remove them (`cifmw_public_endpoints_dns_state=absent`) before changing a name or the VIP.

**The catalog shows `*.apps.<cluster>` instead of the custom hostname.** A custom `endpointURL` is silently discarded unless the public Service is really a `LoadBalancer`: the operator overwrites it with the hostname of the Route. Check that the Service has the MetalLB annotations and an `EXTERNAL-IP`, and that no Route exists for the service.

**Wrong port.** The port in the `endpointURL` must match the front port of the Service. Compare `oc get svc` with the catalog (`openstack endpoint list --interface public`).

**A client gets the internal certificate.** The public virtual host `ServerName` is not set from the `endpointURL` for that service, so the default vhost answers. The service operator has to support it. Check with `openssl s_client -connect <host>:<port> -servername <host>` and look at the subject.

**Certificate trust fails for an external client.** The chain is not in `combined-ca-bundle`, or the certificate has no SAN for the hostname. Check the `public-byo-cert` secret and the `byo-ca-bundle` secret created by `public_endpoints_byo_cert.yml`.

**The VIP is not reachable from controller-0.** controller-0 is off-subnet, so it goes through the router VM (`172.21.0.1`). Check the route to `172.21.0.0/24` on controller-0, that forwarding is enabled on the router, and that the nodes have the policy routing (`public_endpoints_policy_routing.yml`, run again after the post-ceph stage).

## Validating

`public_endpoints_validate.yml` checks every public endpoint of the catalog from controller-0, plus Horizon and the noVNC proxy, before the tests, and its messages name the likely cause of each failure above. It runs from `cifmw_setup` before the tests when `cifmw_run_tests` is set, and is skipped with `cifmw_setup_validate_public_endpoints: false`.
