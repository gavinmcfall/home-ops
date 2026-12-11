# 2027: 4 Gbps Hyperfibre + 10G LAN

Plan for moving the house to a 4 Gbps Hyperfibre connection and putting the
NAS, the cluster nodes and the desktop on 10G, with two bonded 10G links per
server. Part of Phase 5 of the [infrastructure roadmap](README.md); this
settles open decision #7 (ISP).

**Status**: Draft, 2026-12-04. Nothing bought, nothing changed.

---

## Where things stand (read live from the UDM-Pro, 2026-12-04)

| Thing | Today | Bottleneck for 4G / 10G |
|---|---|---|
| Gateway | UDM-Pro, UniFi OS 6.0.17 | Routes ~3.5 Gbps at most, IPS well under 1 Gbps. **Cannot carry 4 Gbps.** |
| Cluster nodes (3× MS-01) | `bond1` = 2× X710 SFP+ in LACP → USW Aggregation (LAGs on ports 1+2, 3+4, 5+6), 10G each, Ceph VLAN 100 only | `bond0` (management, NAS, Ceph public, **internet**) is one igc port → PoE Switch ports 11–13 at **1G** |
| Citadel (R730, TrueNAS, 10.90.1.69) | On-board RJ45 → Citadel Server Switch (Flex Mini) at **1G** | The SFP+ card in the [V2 connectivity plan](../ai-context/PHYSICAL-CONNECTIVITY.md) was never fitted |
| Desktop | In-wall Cat6 to the rack, short run | Lands on a 1G port |
| USW Aggregation (8× SFP+) | LAG works, but ports 1–6 are the node LAGs, 8 is the US48 uplink, **only 7 is free** | Out of ports: two links each for 3 nodes and Citadel, plus desktop, gateway and uplinks, is 12 |
| PoE Switch (US-24-250W) | APs, node igc ports, uplinks to US48 over a **1G SFP** | Every node's internet traffic crosses this 1G uplink |
| UniFi Protect | Installed, not running | No camera storage to carry over, so the new gateway doesn't need drive bays |

---

## Target

One SFP+ core switch with enough ports for a two-link LACP bond on every
server. Everything 10G lands on it directly.

```
ONT (10GBASE-T) ──► Gateway WAN1                Gateway WAN2 ◄── 5G failover (roadmap #5)
                     │ LAN 10G SFP+
                     ▼
        USW Pro Aggregation (28× 10G SFP+, 4× 25G SFP28)
   1+2   stanton-01  LACP  (DAC)
   3+4   stanton-02  LACP  (DAC)
   5+6   stanton-03  LACP  (DAC)
   7+8   Citadel     LACP  (DAC, new X710-DA2)
   9     desktop     10GBASE-T SFP+ module → in-wall Cat6
   10    gateway LAN (DAC)
   11    US48 uplink (DAC)
   12    PoE Switch uplink (1G SFP module; APs only need 1G)
   13–28 spare, 25G ports spare
```

| Flow | Speed |
|---|---|
| Desktop ↔ internet | 4G (ISP-limited) |
| Desktop ↔ Citadel / cluster | 10G |
| Nodes ↔ internet, NAS, LAN | 2× 10G LACP to the core, 4G out |
| Nodes ↔ nodes (Ceph) | 2× 10G LACP (unchanged) |
| Citadel ↔ nodes (NFS, VolSync, Kopia) | 2× 10G LACP |

LACP spreads *different flows* across the two links. A single stream (one
`iperf3`, one NFS mount) still tops out at 10G; many streams together get
close to 20G.

The old USW Aggregation is freed up. It could become a second core for a
later two-switch design, or be sold.

---

## Decisions

| # | Decision | Recommendation | Why |
|---|---|---|---|
| A | ISP | **Voyager Hyperfibre 4000** (or any retailer that allows your own router) | Bring-your-own-router keeps the UniFi gateway as the edge (BGP to Cilium, firewall, VLANs). 2degrees' help pages say Hyperfibre needs their supplied modem, which would sit in front of the gateway. Both give IPv6, which Bigpipe doesn't. Prices seen: Voyager ~$184/mo (12 mo), 2degrees ~$175/mo, both unconfirmed. Hyperfibre isn't available everywhere, so check the address first. |
| B | Gateway | **UDM Pro Max** | Rack-mount 1U, drops into the UDM-Pro's slot. Rated 5 Gbps with IPS (enough for 4G with IPS on), ~7 Gbps raw. WAN = 10G SFP+ + 2.5G RJ45, so the 5G failover keeps a WAN2. Needs a 10GBASE-T SFP+ module for the ONT's copper port. *Cheaper alternative:* UCG Fiber (~US$279, 5 Gbps IPS, ~9 Gbps raw, built-in 10G RJ45) if a box on a shelf is fine. EFG is overkill. |
| C | Core switch | **USW Pro Aggregation** (28× 10G SFP+, 4× 25G) | Enough ports for six LACP pairs plus extras, all SFP+, so the MS-01s and Citadel use cheap DACs. Reseller MSRP ~US$952. *Confirm LACP on Ubiquiti's spec page before buying*: my search confirmed it for the Pro XG Aggregation but not this model, though the 8-port USW Aggregation you have already does it. The Pro XG Aggregation (25G ports, ~US$2,499) is more than this needs. |
| D | Citadel NIC | **Intel X710-DA2** | Same i40e family as the MS-01s. Two ports → LACP pair on 7+8. |
| E | Desktop NIC | Any 10GBASE-T PCIe card (Intel X550-T1 or a Marvell AQC113 card) | The in-wall Cat6 run is short enough for 10G (Cat6 is fine under ~55m). Check the motherboard first: some boards already have 10G or 5G. |
| F | Node default route | Move `bond0`'s address and default route onto `bond1` (untagged or a VLAN on the LACP bond); keep an igc port as a 1G fallback | Without this, nodes still reach the internet and NAS over 1G however fast the switch is. Reuses the V2 draft's `talconfig.yaml` approach, one node at a time. |

---

## Order of work

None of the LAN work depends on the ISP, so it can start before the fibre
install.

1. **Core switch in.** Rack the Pro Aggregation, adopt it, turn firmware
   auto-update **off** before anything depends on it. Pre-build the LAG port
   profiles (1+2, 3+4, 5+6, 7+8) and VLAN 100.
2. **Move nodes across, one at a time.** Set Ceph `noout`, move one node's two
   DACs from the old Aggregation to its LAG pair, wait for HEALTH_OK, repeat.
   During the move the two switches must be linked (old Agg ↔ new core) so
   VLAN 100 stays one network.
3. **Citadel to 10G.** Fit the X710-DA2, DACs into 7+8, TrueNAS LACP lagg
   with the existing IP moved onto it. Keep the on-board port on the US48 as
   a management fallback.
4. **Nodes' default route to `bond1`** (decision F). Talos change, one node at
   a time, Ceph `noout`, HEALTH_OK between nodes.
5. **Desktop.** Fit the NIC, re-patch its wall port to the 10GBASE-T module
   on port 9.
6. **Gateway swap.** Back up the UDM-Pro's Network settings, restore onto the
   UDM Pro Max, check BGP peering with Cilium and port-forwards, then move the
   LAN onto core port 10.
7. **Hyperfibre install.** Chorus fits the ONT; ONT 10G port → 10GBASE-T SFP+
   module → gateway WAN1 (VLAN 10, IPoE as the retailer specifies). Cancel
   Bigpipe only once 4G is up and tested.
8. **Verify.** `iperf3` desktop ↔ Citadel (~9.4 Gbps single stream),
   node ↔ Citadel with `-P 4` (should exceed 10G across the bond), a speed
   test from the desktop and from a pod (~4G), pull one DAC per bond and
   confirm traffic survives, and fail over to 5G on WAN2.

---

## Risks

- **One core switch carries everything** (Ceph replication, gateway, NAS,
  uplinks). LACP protects against a dead cable or port, not a dead switch.
  The igc fallback on each node and Citadel's on-board port via the US48 are
  the only way round it. True switch redundancy would need two switches with
  MLAG, which UniFi doesn't offer at this tier; not proposed.
- **Firmware auto-update on the core switch** would take the whole cluster
  down (the US-24-250W's auto-update caused the 2026-09-10 etcd outage).
  Keep it off and update by hand.
- **10GBASE-T SFP+ modules run hot.** Two are planned (desktop port, gateway
  WAN). Keep them out of adjacent cages where possible.
- **Hyperfibre retail terms change.** Confirm current price, contract and
  bring-your-own-router before signing.
- **Gateway restore across models.** Check port mapping and WAN settings after
  restore rather than assuming.

---

## Sources

- Router requirements and ONT 10G port: [Voyager Hyperfibre requirements](https://support.voyager.nz/knowledgebase/article/KA-01278/), [Enable Hyperfibre service description](https://www.enable.net.nz/assets/Enable-Service-Description-for-Hyperfibre-March-2026-Final.pdf)
- 2degrees modem requirement: [2degrees Fibre and Hyperfibre RGW changes](https://2degrees.nz/help/broadband-help/manage-account/fibre-and-hyperfibre-rgw-changes)
- Plans: [Voyager Hyperfibre](https://voyager.nz/home/hyperfibre), [2degrees Hyperfibre](https://www.2degrees.nz/broadband/hyperfibre), [Canstar: what is Hyperfibre](https://www.canstar.co.nz/internet/what-is-hyperfibre-broadband/)
- Gateways: [UniFi cloud gateways](https://store.ui.com/us/en/category/all-cloud-gateways), [UDM Pro Max tech specs](https://techspecs.ui.com/unifi/cloud-gateways/udm-pro-max?s=us), [ComputingForGeeks gateway comparison](https://computingforgeeks.com/unifi-cloud-gateway-compared/)
- Switches: [USW Pro Aggregation (SHI listing)](https://www.shi.com/product/42597229/Ubiquiti-UniFi-Switch-Pro-Aggregation), [USW Pro XG Aggregation tech specs](https://techspecs.ui.com/unifi/switching/usw-pro-xg-aggregation)
